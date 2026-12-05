"""SGS grouped holdout using NASA 2018 observations only, not compiled bed."""
import argparse
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
import xarray as xr
from scipy.ndimage import binary_dilation
from scipy.spatial import cKDTree
from app.data_basis import describe_data_basis, annotate_output
from data_pipeline.validate_sgs import metrics


def grid_records(frame,x,y):
    """Keep original trajectory identity while averaging records in 500 m cells."""
    d=frame.copy()
    valid=np.isfinite(d[['x','y','bed_m','thickness_m','surface_m']]).all(axis=1)&(d.thickness_m>0)
    valid &= np.abs(d.surface_m-d.thickness_m-d.bed_m)<=0.05
    d=d.loc[valid].copy()
    d['col']=np.floor((d.x-float(x[0])+250)/500).astype(int)
    d['row_grid']=np.floor((d.y-float(y[0])+250)/500).astype(int)
    d=d[(d.col>=0)&(d.col<len(x))&(d.row_grid>=0)&(d.row_grid<len(y))]
    return d.groupby(['trajectory_id','row_grid','col']).bed_m.agg(['sum','count']).reset_index()


def field_from_records(records,shape):
    result=np.full(shape,np.nan)
    if records.empty:return result
    grouped=records.groupby(['row_grid','col'])[['sum','count']].sum().reset_index()
    result[grouped.row_grid,grouped.col]=grouped['sum']/grouped['count']
    return result


def track_fields(records,heldout,shape):
    withheld=records.trajectory_id.isin(heldout)
    test=field_from_records(records[withheld],shape)
    train=field_from_records(records[~withheld],shape)
    # Discard other-track measurements in shared cells and a 1 km square guard.
    train[binary_dilation(np.isfinite(test),iterations=2)]=np.nan
    return train,test


def select_track_windows(records,shape):
    counts=records.groupby('trajectory_id').size().sort_values(ascending=False)
    eligible=[]
    for track in counts.index:
        train,test=track_fields(records,{track},shape)
        for row in range(0,shape[0]-49,25):
            for col in range(0,shape[1]-49,25):
                ntrain=int(np.isfinite(train[row:row+50,col:col+50]).sum())
                ntest=int(np.isfinite(test[row:row+50,col:col+50]).sum())
                if ntrain>=30 and ntest>=20:
                    eligible.append({'heldout_trajectory':str(track),'row':row,'col':col,'training_cells':ntrain,'test_cells':ntest})
    chosen=[]
    # Selection uses data coverage only, never prediction errors.
    for item in sorted(eligible,key=lambda a:(-a['test_cells'],-a['training_cells'],a['heldout_trajectory'],a['row'],a['col'])):
        if any(item['heldout_trajectory']==p['heldout_trajectory'] for p in chosen):continue
        if any(abs(item['row']-p['row'])<70 and abs(item['col']-p['col'])<70 for p in chosen):continue
        chosen.append(item)
        if len(chosen)==3:break
    if len(chosen)<3:raise ValueError('Insufficient separated track holdouts')
    # Every selected trajectory is excluded from every training dataset.
    heldout={p['heldout_trajectory'] for p in chosen}
    train,_=track_fields(records,heldout,shape)
    for p in chosen:
        p['training_cells_all_tracks_excluded']=int(np.isfinite(train[p['row']:p['row']+50,p['col']:p['col']+50]).sum())
        if p['training_cells_all_tracks_excluded']<20:raise ValueError('Too few remaining training cells')
    return chosen


def enrich_source_report(folder,source,context):
    """Add validation source attribution; never change samples or run metrics."""
    basis=describe_data_basis(source,'sgs')
    basis['validation_context']=context
    for name in ['summary.json','execution.json','data_basis.json']:
        path=folder/name
        raw=path.read_bytes()
        (folder/({'summary.json':'summary0.json','execution.json':'execute0.json','data_basis.json':'basis0.json'}[name])).write_bytes(raw)
        value=json.loads(raw)
        if name=='summary.json':value['data_basis']=basis
        elif name=='execution.json':value['summary']['data_basis']=basis
        else:value=basis
        path.write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')
    output_file=folder/'result.nc'
    with xr.open_dataset(output_file,engine='scipy') as f:
        original=f.load()
    (folder/'source0.nc').write_bytes(output_file.read_bytes())
    enriched=annotate_output(original.copy(deep=True),source,'sgs')
    np.testing.assert_array_equal(enriched.bed.values,original.bed.values)
    enriched.to_netcdf(output_file,engine='scipy')
    (folder/'source_note.json').write_text(json.dumps({'operation':'Source attribution added by radar-track validation runner; scientific samples and numeric metrics unchanged','created_utc':datetime.now(timezone.utc).isoformat(),'context':context},indent=2),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--radar-csv',type=Path,required=True)
    parser.add_argument('--base',default='http://127.0.0.1:8003')
    parser.add_argument('--plan-only',action='store_true')
    args=parser.parse_args();backend=args.backend.resolve()
    def api(path,body=None):
        request=urllib.request.Request(args.base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=660) as response:return json.load(response)
    full=api('/prepare',{'dataset_id':'stancomb-wills-prepared','region_id':'stancomb-wills'})
    with xr.open_dataset(backend/'generated/preparations'/full['id']/'dataset.nc',engine='scipy') as f:base=f.load()
    frame=pd.read_csv(args.radar_csv,dtype={'trajectory_id':str})
    records=grid_records(frame,base.x.values,base.y.values)
    plan=select_track_windows(records,(base.sizes['y'],base.sizes['x']))
    print('Frozen plan:',json.dumps(plan),flush=True)
    if args.plan_only:return
    folder=backend/'generated/validation'/('radar_tracks_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));folder.mkdir(parents=True)
    heldout={p['heldout_trajectory'] for p in plan}
    train_all,_=track_fields(records,heldout,(base.sizes['y'],base.sizes['x']))
    source_hash=hashlib.sha256(args.radar_csv.read_bytes()).hexdigest()
    report={'protocol':'Raw NASA 2018 bed observations only. Three whole trajectory IDs excluded globally from all conditioning. 500 m cell means, 1 km guard around all withheld-track cells. No compiled bed values or initial bed field used. Fixed 5 km and 20 km exponential SGS plus IDW benchmark. No tuning on these test targets.',
            'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'radar_csv_sha256':source_hash,'source_url':'https://data.source.coop/englacial/bedmap/data/NASA_2018_ICEBRIDGE_AIR_BM3.parquet',
            'plan':plan,'heldout_trajectories':sorted(heldout),'seeds':[201,202,203],
            'limitations':['Grouped holdout within the NASA 2018 campaign, not an independent new campaign.','500 m means of radar-derived observations, not truth at every location.','Coverage-selected windows; coordinates are EPSG:3031 and source bed elevations use the standardized Bedmap WGS84 convention.','Three draws per setting; no calibrated uncertainty or MCMC inference claim.','The 20 km setting was selected in earlier compiled-data experiments; those data may share survey provenance.'],
            'runs':[],'tiles':[]}
    (folder/'frozen_plan.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    errors={'5000':[],'20000':[],'idw':[]}
    for i,selected in enumerate(plan):
        row,col=selected['row'],selected['col'];ys=slice(row,row+50);xs=slice(col,col+50)
        target_all=field_from_records(records[records.trajectory_id.eq(selected['heldout_trajectory'])],train_all.shape)
        truth=target_all[ys,xs];train=train_all[ys,xs].copy();observed=np.isfinite(train);test=np.isfinite(truth)
        x=base.x.values[xs];y=base.y.values[ys];xx,yy=np.meshgrid(x,y)
        # Only bed + coordinates enter SGS. No source surface or compiled bed.
        ds=xr.Dataset({'bed':(('y','x'),train)},coords={'x':x,'y':y},attrs={
            'source_file':args.radar_csv.name,'source_sha256':source_hash,'input_type':'raw_radar_track_data',
            'bed_derivation':'500 m cell means of standardized NASA 2018 bedrock altitude; selected whole trajectories and guard cells excluded',
            'conditioning_description':'NASA 2018 radar bed observations from training trajectories only; no compiled repository bed or SGS initialization',
            'observation_source_url':report['source_url'],'vertical_reference_status':'Standardized Bedmap source observations use WGS84; no conversion of elevations performed',
            'processing':report['protocol']})
        pid=str(uuid4());prep=backend/'generated/preparations'/pid;prep.mkdir(parents=True)
        ds.to_netcdf(prep/'dataset.nc',engine='scipy')
        (prep/'status.json').write_text(json.dumps({'id':pid,'status':'completed','dataset_id':'stancomb-wills-prepared','region_id':'stancomb-wills','cells':2500,'scientific_metadata_status':'provisional','purpose':'raw_radar_track_validation'}))
        xr.Dataset({'training_bed':(('y','x'),train),'heldout_bed':(('y','x'),truth)},coords={'x':x,'y':y}).to_netcdf(folder/f'tile_{i}_truth.nc',engine='scipy')
        info={**selected,'tile':i,'training_preparation_id':pid,'test_cells':int(test.sum()),'metrics':{}}
        distance,index=cKDTree(np.column_stack([xx[observed],yy[observed]])).query(np.column_stack([xx[test],yy[test]]),k=12)
        weight=1/np.maximum(distance,1)**2
        pred=np.sum(weight*train[observed][index],axis=1)/weight.sum(axis=1)
        info['metrics']['idw']=metrics(pred,truth[test]);errors['idw'].extend((pred-truth[test]).tolist())
        for length in [5000,20000]:
            draws=[]
            for seed in report['seeds']:
                settings={'radius':30000,'num_points':12,'variogram':{'major_range':length,'minor_range':length,'azimuth':0,'sill':1,'nugget':0,'vtype':'exponential'}}
                experiment=api('/experiments',{'preparation_id':pid,'method':'sgs','random_seed':seed,'name':f'Raw radar track test {i} range {length} seed {seed}','parameters':settings})
                run=api(f'/experiments/{experiment["id"]}/run',{})
                if run['status']!='completed':raise RuntimeError(str(run))
                run_folder=backend/'generated/experiments'/experiment['id']/run['run_id']
                with xr.open_dataset(run_folder/'result.nc',engine='scipy') as f:bed=f.bed.values.copy()
                np.testing.assert_allclose(bed[observed],train[observed],rtol=0,atol=1e-6)
                enrich_source_report(run_folder,ds,{'heldout_trajectories':sorted(heldout),'test_trajectory':selected['heldout_trajectory'],'protocol':report['protocol']})
                draws.append(bed)
                report['runs'].append({'tile':i,'range_m':length,'seed':seed,'experiment_id':experiment['id'],'run_id':run['run_id']})
                (folder/'progress.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
                print(f'tile={i} range={length} seed={seed}: completed',flush=True)
            draws=np.stack(draws);np.save(folder/f'tile_{i}_range_{length}.npy',draws)
            pred=draws.mean(axis=0)[test];info['metrics'][str(length)]=metrics(pred,truth[test]);errors[str(length)].extend((pred-truth[test]).tolist())
        report['tiles'].append(info)
    report['pooled_test_metrics']={name:metrics(values,np.zeros(len(values))) for name,values in errors.items()}
    report['improvement_20km_over_5km_percent']=100*(1-report['pooled_test_metrics']['20000']['rmse_m']/report['pooled_test_metrics']['5000']['rmse_m'])
    (folder/'radar_track_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'folder':str(folder),'metrics':report['pooled_test_metrics'],'improvement_percent':report['improvement_20km_over_5km_percent']},indent=2),flush=True)


if __name__=='__main__':main()
