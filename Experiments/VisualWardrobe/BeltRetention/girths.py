"""Context for loss of support. A horizontal hull is not an oblique sliding constraint."""
import csv, json, sys
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull
from setup_case import matrix, repo
from measure import table, norm

sys.path.insert(0,str(repo/'Experiments/BakedWardrobe/UEPlayback/Matrix'))
from sections import girth


def sample(source):
    folder=source.parents[1]/source.stem
    cfg=json.loads((folder/'case.json').read_text())
    rig=np.load(matrix/cfg['body']/'rig.npz')
    hip=10*rig['hips_z']
    rest=10*rig['vertices_cm']
    bones=rig['indices'][np.arange(len(rest)),np.argmax(rig['weights'],axis=1)]
    region=np.logical_or.reduce([np.char.startswith(rig['labels'][bones],x)
                                 for x in ('spine','pelvis','upperleg')])
    f=rig['faces']
    t=f[region[f].all(axis=1)]
    edges=t[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    with source.with_suffix('.csv').open() as stream:
        rows=list(csv.DictReader(stream))
    with np.load(source) as z:
        ring=z['rings'][1] if 'rings' in z else None
        top=z['top']
    flip={'settled':120}
    for label,key in [('waistband','hip_mm'),('strap','belt_level_mm')]:
        if key=='belt_level_mm' and ring is None:
            continue
        offset=float(10*rig['waist_z']-hip) if key=='belt_level_mm' else 0
        i=next((int(r['k']) for r in rows if float(r[key])+offset<0),None)
        if i is not None:
            flip[label]=i
    if len(rows)>121:
        flip['end']=int(rows[-1]['k'])
    ks=list(flip.values())
    with np.load(folder/'motion/targets.npz') as z:
        skin=z['p'][z['index'][ks]].astype(float)*1000
        root=z['m'][ks,0]
    with np.load(folder/'motion/W49/trajectory.npz') as z:
        v=z['x'][ks].astype(float)*1000
        skin_ids=z['ids']
        cloth=v[:,len(z['mass']):]
    for j,(label,k) in enumerate(flip.items()):
        def local(p):
            return (p-root[j,:,3]*10)@root[j,:,:3]
        base=girth(local(skin[j])[edges],hip)
        skin[j,skin_ids]=v[j,:len(skin_ids)]
        pressed=girth(local(skin[j])[edges],hip)
        item=dict(case=source.stem,event=label,k=k,clip=rows[k]['clip'],
                  pose_hip_mm=round(base,2),deformed_hip_mm=round(pressed,2),
                  change_mm=round(pressed-base,2))
        for prefix,ids in [('top',top),('belt',ring)]:
            points=local(cloth[j,ids]) if ids is not None else None
            values=(np.median(points[:,2])-hip,np.ptp(points[:,2]),
                    norm(points-np.roll(points,1,axis=0)).sum(),
                    ConvexHull(points[:,:2]).area) if ids is not None else (None,)*4
            for key,val in zip(('hip','span','length','planar_hull'),values):
                item[prefix+'_'+key+'_mm']=round(val,2) if val is not None else ''
        yield item


if __name__=='__main__':
    dest=Path(sys.argv[1])
    table(dest/'sections.csv',[r for p in sorted(dest.glob('*.npz'))
                               if not p.name.startswith('Archive_') for r in sample(p)])
