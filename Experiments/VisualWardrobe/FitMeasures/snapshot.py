"""Extract and check one direct equilibrium sample using the UE1 convention."""
import hashlib
import os
import json
from pathlib import Path
import sys
import numpy as np
from measures import lab, NAMES, CODES, norm, profile, item, save, sew_paths, contour_lengths
from study import Geometry
from fit_inputs import strain


def body_state(b,k,src,direct,r,g):
    folder=(src if b in NAMES[:3] else direct)/b
    path=folder/'block0'/k
    assert json.loads((path/'exit.json').read_text())['exit']==0
    seconds=json.loads((path/'exit.json').read_text())['elapsed_s']
    audit=json.loads((path/'audit.json').read_text())
    assert audit['counts']['pressure']==1 and audit['settings']['solve']['doselfcollisions']==1
    with np.load(folder/(k+'.npz')) as item:
        for key in item.files:
            if key!='start':
                np.testing.assert_array_equal(item[key],g[key])
    if b in NAMES[:3]:
        x=np.load(path/'body.npy',mmap_mode='r')[121]
        old=np.load(path/'cloth.npy',mmap_mode='r')
        y=old[121]
        behind=old[101]
        seconds='' # archived whole block has a different duration
    else:
        os.environ.update(SF70=str(folder),AC=str(folder/'slot'),P0=str(folder/'slot'),PREV=str(folder))
        sys.path.insert(0,str(lab.parent/'BakedWardrobe/SideFX/RepeatedMotion'))
        import joints
        joints.rig=r
        data=np.load(path/'trajectory.npz')
        ids,v=data['ids'],data['x']
        assert len(v)==122 and len(data['mass'])==len(ids)+5
        assert np.isfinite(v).all()
        x=np.load(folder/'block0/targets.npz')['p'][0].copy()
        delta=(v[121:122,:len(ids)]-x[ids])*1000
        x[ids]+=joints.bake_arms(ids,delta,6.)[0]/1000
        y=v[121,len(data['mass']):]
        behind=v[101,len(data['mass']):]
    return (np.ascontiguousarray(x,float)*1000,np.ascontiguousarray(y,float)*1000,
            np.ascontiguousarray(behind,float)*1000,seconds)


def extract(key,b,archive,direct,patterns,lib,folder):
    g,info=item(patterns,key)
    r=profile(b,archive,direct)
    x,y,old,seconds=body_state(b,key,archive,direct,r,g)
    geo=Geometry(lib,r['faces'],g)
    assert x.shape==(68558,3) and y.shape==(len(g['mass']),3)
    pairs=geo.pairs(x,[y])[0,:2]
    h=geo.closest(x,y)[0]
    s=strain(g,y)
    category='upper' if 'waistband' not in info['supports'] else 'skirt'
    supports=np.unique(np.concatenate([v for name,v in info['supports'].items() if name!='underband']))
    paths=sew_paths(g,info)
    flat=contour_lengths(paths,g['uv'])
    current=contour_lengths(paths,y[g['labels']])
    lengths=[dict(code=key,body=b,path=name,flat_mm=flat[name],direct_mm=value,ratio=value/flat[name])
             for name,value in current.items()]
    ref_z=float(r['waist_z'])*10 if category=='skirt' else np.mean(
        [r['bone_heads_cm'][list(r['labels']).index('upperarm01.'+side),2]*10 for side in ('L','R')])
    summary=dict(code=key,body=b,seconds=seconds,zone=category,contact=pairs[0],self=pairs[1],
                 nodes=len(y),support_z_mm=np.median(y[supports,2]),offset_mm=np.median(y[supports,2])-ref_z,
                 support_gap_mm=np.median(abs(h[supports])),near5_pct=100*np.mean(abs(h[supports])<=5),
                 shift_20_mm=np.median(y[supports,2]-old[supports,2]),
                 p95_change_20_mm=np.percentile(norm(y-old),95),peak=s.max(),
                 over_pct=np.average((s>g['work_ratio']).any(1),weights=g['area_mm2'])*100,
                 compressed_bytes=0,xyz_hash=hashlib.sha256(y.tobytes()).hexdigest())
    out=folder/f'{key}_{b}.npz'
    np.savez_compressed(out,skin=x,cloth=y)
    summary['compressed_bytes']=out.stat().st_size
    return summary,lengths


if __name__=='__main__':
    archive,direct,patterns,lib,folder=map(Path,sys.argv[1:6])
    folder.mkdir()
    rows=[]; lengths=[]
    for code in CODES:
        for b in (NAMES if code=='W44' else NAMES[:4]):
            if '--partial' in sys.argv and b not in NAMES[:3] and not (direct/b/'block0'/code/'exit.json').exists():
                continue
            row,features=extract(code,b,archive,direct,patterns,lib,folder)
            rows.append(row)
            lengths+=features
            print(code,b,row['contact'],row['self'],row['offset_mm'],row['shift_20_mm'],flush=True)
    save(folder/'direct.csv',rows)
    save(folder/'contours.csv',lengths)
