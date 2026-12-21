"""Replay an unsupported waist without converting it to a pinned Chaos guide."""
from pathlib import Path
import sys
import csv
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from tracks import Model,SimpleNamespace,follow_skin,save
from inputs import Geometry,previous


def check(job):
    out,src,name=job
    m=Model('W09','B')
    folder=src/name
    with np.load(folder/'motion/targets.npz') as z:
        poses=z['p']
        mats=z['m']
        index=z['index']
    with np.load(folder/'motion/W49/trajectory.npz') as z:
        ids=z['ids']
        x=z['x']
        mass=len(z['mass'])
    faces=np.load(folder/'W49.npz')['f']
    geo=Geometry(previous/'geometry.so',faces,m.g)
    rows=list(csv.DictReader((src/'data'/(name+'.csv')).open()))
    samples=sorted({54,55,56,*range(120,181),361,452,542,783,874,964,1025})
    results=[]
    tops=[]
    for i in samples:
        r=rows[i]
        assert int(r['k'])==i
        p=poses[index[i]].astype(float)
        p[ids]=x[i,:len(ids)]
        p*=1000.
        cloth=x[i,mass:].astype(float)*1000.
        y=follow_skin(m,SimpleNamespace(matrix_cm=mats[i]),p,0.)
        t=m.geo.correct(p,y,m.warp)
        tops.append(t)
        hits=m.geo.pairs(p,[t])[0]
        pair=geo.pairs(cloth,[t])[0,0]
        results.append(dict(case=name,k=i,hip_mm=float(r['hip_mm']),belt_mm=float(r['belt_mm']),
                threads=int(r['threaded']),body_loop=int(r['body_loop']),body_skirt=int(r['body_skirt']),
                body_top=hits[0],top_self=hits[1],top_outfit=pair))
    np.save(out/(name+'_top.npy'),np.stack(tops).astype('f'))
    return results


if __name__=='__main__':
    out,src=map(Path,sys.argv[1:3])
    with ProcessPoolExecutor(max_workers=2) as pool:
        parts=pool.map(check,[(out,src,name) for name in ['RibMotion_B_665','LoopsBoth']])
        save(out/'failure.csv',[r for series in parts for r in series])
