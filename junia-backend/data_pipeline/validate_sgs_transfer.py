"""Test a frozen SGS candidate on new windows, without further tuning."""
import argparse
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import xarray as xr
from scipy.ndimage import binary_dilation
from scipy.spatial import cKDTree
from data_pipeline.validate_sgs import metrics


def holdout_blocks(bed, seed, block_cells=4):
    observed=np.isfinite(bed)
    yy,xx=np.indices(bed.shape)
    labels=(yy//block_cells)*1000+xx//block_cells
    groups=np.unique(labels[observed])
    rng=np.random.default_rng(seed)
    for _ in range(100):
        withheld=np.isin(labels,rng.permutation(groups)[:max(2,len(groups)//5)])
        test=withheld & observed
        train=observed & ~binary_dilation(withheld,iterations=1)
        if train.sum()>=30 and test.sum()>=15:return train,test
    raise ValueError('Insufficient buffered spatial holdout data')


def overlaps(bounds, old, margin=10000):
    xmin,ymin,xmax,ymax=bounds
    return not (xmax<old[0]-margin or xmin>old[2]+margin or ymax<old[1]-margin or ymin>old[3]+margin)


def choose_transfer_windows(ds, old_bounds, count=6):
    candidates=[]
    for row in range(0,ds.sizes['y']-19,20):
        for col in range(0,ds.sizes['x']-19,20):
            tile=ds.isel(y=slice(row,row+20),x=slice(col,col+20))
            bounds=[float(tile.x.min()),float(tile.y.min()),float(tile.x.max()),float(tile.y.max())]
            observed=int(np.isfinite(tile.bed).sum())
            if not (80<=observed<=300) or int((tile.bedmap_mask==1).sum())<300:continue
            if any(overlaps(bounds,old) for old in old_bounds):continue
            try:holdout_blocks(tile.bed.values,seed=20261130)
            except ValueError:continue
            candidates.append(dict(row=row,col=col,bounds=bounds,observed=observed))
    if len(candidates)<count:raise ValueError('Not enough new windows')
    chosen=[min(candidates,key=lambda c:(abs(c['observed']-150),c['row'],c['col']))]
    while len(chosen)<count:
        allowed=[c for c in candidates if all(not overlaps(c['bounds'],p['bounds'],margin=10000) for p in chosen)]
        if not allowed:raise ValueError('Not enough separated windows')
        def score(c):
            distance=min((c['row']-p['row'])**2+(c['col']-p['col'])**2 for p in chosen)
            return distance,-abs(c['observed']-150),-c['row'],-c['col']
        chosen.append(max(allowed,key=score))
    return chosen


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',default='http://127.0.0.1:8003')
    p.add_argument('--backend',type=Path,default=Path(__file__).resolve().parents[1])
    args=p.parse_args();backend=args.backend.resolve()
    def api(path,body=None):
        req=urllib.request.Request(args.base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=660) as response:return json.load(response)
    if not api('/capabilities')['scientific_execution']:raise RuntimeError('Scientific API unavailable')
    parent=max((backend/'generated/validation').glob('*/validation_report.json'),key=lambda x:x.stat().st_mtime)
    previous=json.loads(parent.read_text())
    frozen_range=int(previous['selected_range_m'])
    if frozen_range==5000:raise ValueError('No alternative candidate selected in previous test')
    full=api('/prepare',{'dataset_id':'stancomb-wills-prepared','region_id':'stancomb-wills'})
    with xr.open_dataset(backend/'generated/preparations'/full['id']/'dataset.nc',engine='scipy') as f:source=f.load()
    if source.attrs['source_sha256']!=previous['source_csv_sha256']:raise ValueError('Source CSV changed')
    chosen=choose_transfer_windows(source,[t['bounds'] for t in previous['tiles']])
    folder=backend/'generated/validation'/('transfer_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True,exist_ok=False)
    report={'created_utc':datetime.now(timezone.utc).isoformat(),'source_csv_sha256':source.attrs['source_sha256'],
            'previous_report':str(parent),'previous_report_sha256':hashlib.sha256(parent.read_bytes()).hexdigest(),
            'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'candidate_range_m':frozen_range,'default_range_m':5000,'seeds':[101,102,103,104,105],
            'protocol':'Frozen candidate versus demo default on six new 20x20 windows. Windows chosen by coverage and spatial separation before errors, at least 10 km outside previous tile bounding boxes. 4x4-cell spatial blocks withheld; 500 m guard. No additional model selection on this test.',
            'limitations':['Internal validation of gridded radar-derived bed, not independent raw-survey validation.','Coverage-selected windows are not a representative sample of the full glacier.','Five-draw min/max coverage has no nominal confidence level; it is exploratory, not calibrated uncertainty.','Does not assess MCMC, SMB units, or convergence.'],
            'plan':chosen,'tiles':[],'runs':[]}
    (folder/'frozen_plan.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    all_errors={'default':[],'candidate':[],'idw':[]};rows=[]
    for i,plan in enumerate(chosen):
        tile=source.isel(y=slice(plan['row'],plan['row']+20),x=slice(plan['col'],plan['col']+20)).copy(deep=True)
        train,test=holdout_blocks(tile.bed.values,seed=20261130)
        truth=xr.Dataset({'observed_bed':tile.bed,'training_mask':(('y','x'),train.astype('int8')),'test_mask':(('y','x'),test.astype('int8'))})
        truth.to_netcdf(folder/f'tile_{i}_truth.nc',engine='scipy')
        training=tile.copy(deep=True);training['bed']=tile.bed.where(train)
        training.attrs.update(processing='Transfer validation input: test spatial blocks and guard observations withheld from bed conditioning',validation_protocol=report['protocol'])
        pid=str(uuid4());prep=backend/'generated/preparations'/pid;prep.mkdir(parents=True)
        training.to_netcdf(prep/'dataset.nc',engine='scipy')
        (prep/'status.json').write_text(json.dumps({'id':pid,'status':'completed','dataset_id':'stancomb-wills-prepared','region_id':'stancomb-wills','cells':400,'scientific_metadata_status':'provisional','purpose':'spatial_holdout_validation'}))
        info={**plan,'tile':i,'training_cells':int(train.sum()),'test_cells':int(test.sum()),'training_preparation_id':pid,'high_velocity_cells':int((tile.highvel_mask==1).sum()),'metrics':{}}
        xx,yy=np.meshgrid(tile.x,tile.y)
        distances,idx=cKDTree(np.column_stack([xx[train],yy[train]])).query(np.column_stack([xx[test],yy[test]]),k=12)
        weights=1/np.maximum(distances,1)**2
        idw=np.sum(weights*tile.bed.values[train][idx],axis=1)/weights.sum(axis=1)
        info['metrics']['idw']=metrics(idw,tile.bed.values[test]);all_errors['idw'].extend((idw-tile.bed.values[test]).tolist())
        for label,length in [('default',5000),('candidate',frozen_range)]:
            draws=[]
            for seed in report['seeds']:
                params={'radius':10000,'num_points':12,'variogram':{'major_range':length,'minor_range':length,'azimuth':0,'sill':1,'nugget':0,'vtype':'exponential'}}
                exp=api('/experiments',{'preparation_id':pid,'method':'sgs','random_seed':seed,'name':f'Transfer test tile {i} {label} seed {seed}','parameters':params})
                run=api(f'/experiments/{exp["id"]}/run',{})
                if run['status']!='completed':raise RuntimeError(str(run))
                with xr.open_dataset(backend/'generated/experiments'/exp['id']/run['run_id']/'result.nc',engine='scipy') as f:bed=f.bed.values.copy()
                np.testing.assert_allclose(bed[train],tile.bed.values[train],rtol=0,atol=1e-6)
                draws.append(bed)
                report['runs'].append({'tile':i,'model':label,'range_m':length,'seed':seed,'experiment_id':exp['id'],'run_id':run['run_id']})
                (folder/'progress.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
                print(f'tile={i} {label} seed={seed}: completed',flush=True)
            draws=np.stack(draws);np.save(folder/f'tile_{i}_{label}_draws.npy',draws)
            prediction=draws.mean(axis=0)[test];values=tile.bed.values[test]
            info['metrics'][label]=metrics(prediction,values)
            info['metrics'][label]['five_draw_minmax_coverage']=float(((values>=draws.min(axis=0)[test])&(values<=draws.max(axis=0)[test])).mean())
            all_errors[label].extend((prediction-values).tolist())
            for x,y,z,pred,lo,hi,std in zip(xx[test],yy[test],values,prediction,draws.min(axis=0)[test],draws.max(axis=0)[test],draws.std(axis=0,ddof=1)[test]):
                rows.append({'tile':i,'model':label,'x':float(x),'y':float(y),'truth_m':float(z),'ensemble_mean_m':float(pred),'ensemble_min_m':float(lo),'ensemble_max_m':float(hi),'ensemble_std_m':float(std)})
        report['tiles'].append(info)
    report['pooled_test_metrics']={k:metrics(v,np.zeros(len(v))) for k,v in all_errors.items()}
    report['rmse_improvement_percent']=100*(1-report['pooled_test_metrics']['candidate']['rmse_m']/report['pooled_test_metrics']['default']['rmse_m'])
    report['windows_improved']=sum(t['metrics']['candidate']['rmse_m']<t['metrics']['default']['rmse_m'] for t in report['tiles'])
    report['interpretation']='Frozen candidate has lower pooled error on these additional windows' if report['rmse_improvement_percent']>0 else 'Initial improvement did not transfer; do not recommend candidate as generally more accurate'
    for model in ['default','candidate']:
        subset=[r for r in rows if r['model']==model]
        report['pooled_test_metrics'][model]['five_draw_minmax_coverage']=sum(r['ensemble_min_m']<=r['truth_m']<=r['ensemble_max_m'] for r in subset)/len(subset)
    import csv
    with (folder/'heldout_predictions.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (folder/'transfer_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'output':str(folder),'metrics':report['pooled_test_metrics'],'improvement_percent':report['rmse_improvement_percent'],'windows_improved':report['windows_improved'],'interpretation':report['interpretation']},indent=2),flush=True)


if __name__=='__main__':main()
