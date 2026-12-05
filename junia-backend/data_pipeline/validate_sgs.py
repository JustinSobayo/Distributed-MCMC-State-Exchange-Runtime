"""Spatial holdout evaluation of the existing Docker SGS; no input overwrite."""
import argparse
import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import xarray as xr
from scipy.ndimage import binary_dilation
from scipy.spatial import cKDTree


def split_observations(bed, seed=710, block_cells=4):
    """Whole spatial blocks held out; one-cell guard around holdouts."""
    observed=np.isfinite(bed)
    yy,xx=np.indices(bed.shape)
    blocks=(yy//block_cells)*1000+xx//block_cells
    groups=np.unique(blocks[observed])
    rng=np.random.default_rng(seed)
    for _ in range(100):
        order=rng.permutation(groups)
        n=max(2,len(groups)//5)
        validation=observed & np.isin(blocks,order[:n])
        test=observed & np.isin(blocks,order[n:2*n])
        excluded=np.isin(blocks,order[:2*n])
        train=observed & ~binary_dilation(excluded,iterations=1)
        if train.sum()>=20 and validation.sum()>=10 and test.sum()>=10:
            return train,validation,test
    raise ValueError('Insufficient separated observations for train/validation/test')


def metrics(prediction,truth):
    error=np.asarray(prediction)-np.asarray(truth)
    if not error.size or not np.isfinite(error).all():raise ValueError('Invalid evaluation values')
    return dict(n=int(error.size),mae_m=float(np.abs(error).mean()),rmse_m=float(np.sqrt(np.square(error).mean())),bias_m=float(error.mean()))


def choose_windows(ds):
    chosen=[]
    for band in range(3):
        candidates=[]
        for row in range(band*160,min((band+1)*160,ds.sizes['y']-19),10):
            for col in range(0,ds.sizes['x']-19,10):
                tile=ds.isel(y=slice(row,row+20),x=slice(col,col+20))
                n=int(np.isfinite(tile.bed).sum())
                if 80<=n<=300 and int((tile.highvel_mask==1).sum())>=100:
                    try:split_observations(tile.bed.values)
                    except ValueError:continue
                    candidates.append((abs(n-150),row,col))
        if not candidates:raise ValueError('No suitable observed tile in spatial band '+str(band))
        _,row,col=min(candidates)
        chosen.append(ds.isel(y=slice(row,row+20),x=slice(col,col+20)).copy(deep=True))
    return chosen


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',default='http://127.0.0.1:8003')
    parser.add_argument('--backend',type=Path,default=Path(__file__).resolve().parents[1])
    args=parser.parse_args()
    backend=args.backend.resolve()
    def api(path,body=None):
        req=urllib.request.Request(args.base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=660) as response:return json.load(response)
    if not api('/capabilities')['scientific_execution']:raise RuntimeError('Scientific Docker API is not available')
    folder=backend/'generated/validation'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True,exist_ok=False)
    full=api('/prepare',{'dataset_id':'stancomb-wills-prepared','region_id':'stancomb-wills'})
    source_file=backend/'generated/preparations'/full['id']/'dataset.nc'
    with xr.open_dataset(source_file,engine='scipy') as source:ds=source.load()
    report={'created_utc':datetime.now(timezone.utc).isoformat(),'source_csv_sha256':ds.attrs['source_sha256'],
            'protocol':'Three 20x20 tiles in different northing bands, selected for observation coverage before prediction errors. Spatial blocks of 4x4 cells, one-cell guard. Train-only conditioning and normal-score transformation. Global candidate selected on validation errors; test errors evaluated after selection.',
            'limitations':['Internal spatial cross-validation of radar-derived gridded bed values, not independent raw-survey validation.','Tiles selected for observation coverage, not representative of all Antarctica.','Three seeded realizations per setting; ensemble intervals are exploratory.','SGS only; no claim about MCMC convergence, SMB correction, or MCMC prediction accuracy.'],
            'seeds':[42,43,44],'candidates':[2500,5000,10000,20000],'default_range_m':5000,'tiles':[],'runs':[]}
    tiles=choose_windows(ds)
    for i,tile in enumerate(tiles):
        train,val,test=split_observations(tile.bed.values)
        original_id=str(uuid4());pid=str(uuid4())
        def save_preparation(identifier,data,purpose):
            p=backend/'generated/preparations'/identifier;p.mkdir(parents=True,exist_ok=False)
            data.to_netcdf(p/'dataset.nc',engine='scipy')
            (p/'status.json').write_text(json.dumps({'id':identifier,'status':'completed','dataset_id':'stancomb-wills-prepared','region_id':'stancomb-wills','cells':400,'scientific_metadata_status':'provisional','purpose':purpose}),encoding='utf-8')
        save_preparation(original_id,tile,'validation_source_tile')
        training=tile.copy(deep=True);training['bed']=tile.bed.where(train)
        training.attrs.update(processing='Spatial-holdout validation input: radar-derived bed withheld from conditioning; all remaining variables unused by SGS',validation_protocol=report['protocol'],validation_parent_preparation_id=original_id)
        save_preparation(pid,training,'spatial_holdout_validation')
        truth=xr.Dataset({'observed_bed':tile.bed,'training_mask':(('y','x'),train.astype('int8')),'validation_mask':(('y','x'),val.astype('int8')),'test_mask':(('y','x'),test.astype('int8'))})
        truth.to_netcdf(folder/f'tile_{i}_heldout_truth.nc',engine='scipy')
        xx,yy=np.meshgrid(tile.x,tile.y);xy=np.column_stack([xx[train],yy[train]])
        tree=cKDTree(xy);dist,index=tree.query(np.column_stack([xx.ravel(),yy.ravel()]),k=min(12,int(train.sum())))
        weights=1/np.maximum(dist,1)**2
        idw=(np.sum(weights*tile.bed.values[train][index],axis=1)/weights.sum(axis=1)).reshape(train.shape)
        tile_info={'tile':i,'source_preparation_id':original_id,'training_preparation_id':pid,'bounds':[float(tile.x.min()),float(tile.y.min()),float(tile.x.max()),float(tile.y.max())],'training_cells':int(train.sum()),'validation_cells':int(val.sum()),'test_cells':int(test.sum()),'predictions':{}}
        tile_info['idw_validation']=metrics(idw[val],tile.bed.values[val])
        np.save(folder/f'tile_{i}_idw.npy',idw)
        for length in report['candidates']:
            predictions=[]
            for seed in report['seeds']:
                params={'radius':10000,'num_points':12,'variogram':{'major_range':length,'minor_range':length,'azimuth':0,'sill':1,'nugget':0,'vtype':'exponential'}}
                exp=api('/experiments',{'preparation_id':pid,'method':'sgs','random_seed':seed,'name':f'Validation tile {i} range {length} seed {seed}','parameters':params})
                start=time.monotonic();run=api(f'/experiments/{exp["id"]}/run',{})
                if run['status']!='completed':raise RuntimeError(str(run))
                path=backend/'generated/experiments'/exp['id']/run['run_id']/'result.nc'
                with xr.open_dataset(path,engine='scipy') as f:prediction=f.bed.values.copy()
                np.testing.assert_allclose(prediction[train],tile.bed.values[train],rtol=0,atol=1e-6)
                predictions.append(prediction)
                report['runs'].append({'tile':i,'range_m':length,'seed':seed,'experiment_id':exp['id'],'run_id':run['run_id']})
                print(f'tile={i} range={length} seed={seed}: completed in {time.monotonic()-start:.1f}s',flush=True)
            stack=np.stack(predictions);np.save(folder/f'tile_{i}_range_{length}.npy',stack)
            tile_info['predictions'][str(length)]={'validation':metrics(stack.mean(axis=0)[val],tile.bed.values[val])}
            # No test errors accessed here: selection is based solely on validation.
            (folder/'progress.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        report['tiles'].append(tile_info)
    scores={length:float(np.mean([t['predictions'][str(length)]['validation']['rmse_m'] for t in report['tiles']])) for length in report['candidates']}
    winner=min(scores,key=scores.get)
    report['selected_range_m']=winner;report['validation_mean_tile_rmse_m']=scores
    errors={str(length):[] for length in {winner,5000}};errors['idw']=[]
    for tile in report['tiles']:
        i=tile['tile']
        with xr.open_dataset(folder/f'tile_{i}_heldout_truth.nc',engine='scipy') as truth:
            mask=truth.test_mask.values==1;values=truth.observed_bed.values
            for length in {winner,5000}:
                predictions=np.load(folder/f'tile_{i}_range_{length}.npy');mean=predictions.mean(axis=0)
                errors[str(length)].extend((mean[mask]-values[mask]).tolist())
                tile['predictions'][str(length)]['test']=metrics(mean[mask],values[mask])
            idw=np.load(folder/f'tile_{i}_idw.npy');errors['idw'].extend((idw[mask]-values[mask]).tolist())
    report['pooled_test_metrics']={k:metrics(v,np.zeros(len(v))) for k,v in errors.items()}
    report['improvement_over_default_rmse_percent']=100*(1-report['pooled_test_metrics'][str(winner)]['rmse_m']/report['pooled_test_metrics']['5000']['rmse_m'])
    report['result_status']='candidate_improved_on_this_holdout' if winner!=5000 and report['improvement_over_default_rmse_percent']>0 else 'no_demonstrated_improvement_over_default'
    (folder/'validation_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'output':str(folder),'selected_range_m':winner,'test_metrics':report['pooled_test_metrics'],'improvement_percent':report['improvement_over_default_rmse_percent'],'status':report['result_status']},indent=2),flush=True)


if __name__=='__main__':main()
