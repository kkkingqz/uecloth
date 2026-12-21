"""Neutral belt levels independent of the garment. Record capture and storage costs."""
from pathlib import Path
import csv
import sys
import numpy as np
from measures import chain, profile, NAMES, save


def levels(matrix,direct,out):
    rows=[]
    for b in NAMES:
        r=profile(b,matrix,direct)
        surf=r['vertices_cm']*10
        for dz in (-120,-80,-40,0,40,80):
            org=np.array([0.,r['bone_heads_cm'][0,1]*10,float(r['waist_z'])*10+dz])
            curve,result=chain(surf,r['faces'],org,np.array([0.,0.,1.]))
            width,depth=np.ptp(curve['xyz'][:,:2],axis=0)
            rows.append(dict(body=b,offset_mm=dz,hull_mm=result['hull_mm'],width_mm=width,depth_mm=depth))
    save(out/'levels.csv',rows)


def cost(matrix,direct,out,experiment):
    with (experiment/'direct.csv').open() as stream:
        records=list(csv.DictReader(stream))
    rows=[]
    for row in records:
        b,k=row['body'],row['code']
        folder=experiment/'states'
        path=folder/(k+'_'+b+'.npz')
        with np.load(path) as z:
            x,y=z['skin'],z['cloth']
        r=profile(b,matrix,direct)
        # Store exactly the float32 coordinates in metres changed relative to P0.
        neutral=(r['vertices_cm']/100).astype('f')
        target=(x*.001).astype('f')
        ids=np.flatnonzero((neutral!=target).any(1)).astype('i')
        dest=out/path.name
        np.savez_compressed(dest,ids=ids,skin_m=target[ids],cloth_m=(y*.001).astype('f'))
        with np.load(dest) as packed:
            restored=neutral.copy()
            restored[packed['ids']]=packed['skin_m']
            np.testing.assert_array_equal(restored,target)
            np.testing.assert_array_equal(packed['cloth_m'],(y*.001).astype('f'))
        rows.append(dict(body=b,code=k,seconds=row['seconds'],full_bytes=path.stat().st_size,
                         compact_bytes=dest.stat().st_size,changed_skin_points=len(ids),
                         cloth_points=len(y),donor=int((b,k)!=('B','W49'))))
    save(out/'cost.csv',rows)


if __name__=='__main__':
    matrix,direct,out,experiment=map(Path,sys.argv[1:])
    out.mkdir()
    levels(matrix,direct,out)
    cost(matrix,direct,out,experiment)
