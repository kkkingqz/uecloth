"""Out-of-table controls. Apply a P0 turn on top of a walk or elbow clip offline."""
from pathlib import Path
import sys
import numpy as np
from model import Model, table, rotate
from common import tracks
from fixture import controls, sample, combined
from shape import Probe


def challenge(p,a,z,k):
    m=Model(p,a,k)
    probe=Probe(z,m)
    table4=np.load(z/'compact'/k/'offsets.npy')
    clips={name:v for name,v,_ in tracks(m.folder,1)}
    turn=clips['turn']
    yaw=controls(m,'turn',turn,True)
    rows=[]
    for name in ('walk','elbow'):
        poses=clips[name]
        u=controls(m,name,poses,True)
        motion,ids=combined(poses,turn)
        results=[]
        for j,i in enumerate(ids):
            pose=motion[j]
            skin=m.skin(pose)
            base,r=m.patch(skin)
            a1=sample(table4,yaw[i])
            a2=sample(table4,u[j])
            cloth=np.stack([base,base+rotate(a1,r),base+rotate(a1+a2,r)])
            if j in (0,len(ids)-1):
                assert np.allclose(cloth,m.shirt)
            for method,x,hit in zip(('patch','turn','sum'),cloth,probe.test(skin,*cloth)):
                results.append(dict(method=method,frame=j,hits=hit[0],folds=hit[1],depth=hit[2],ratio=m.g.limits(x)[0]))
        for method in ('patch','turn','sum'):
            q=[r for r in results if r['method']==method]
            row=dict(body=k,clip='turn_'+name,method=method,frames=len(q),contact=sum(r['hits']>0 for r in q),
                     folds=sum(r['folds']>0 for r in q),over=sum(r['ratio']>1 for r in q),
                     ratio=round(max(r['ratio'] for r in q),6),depth=round(max(r['depth'] for r in q),4))
            rows.append(row)
            print(*row.values(),flush=True)
    table(z/f'{k}_combined.csv',rows)

if __name__=='__main__':
    challenge(*map(Path,sys.argv[1:4]),sys.argv[4])
