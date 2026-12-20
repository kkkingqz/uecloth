"""Paired tangential motion on visible vertices near the same body patch in both runs."""
from pathlib import Path
import sys
from scipy.spatial import cKDTree
import numpy as np
from review import Input,take,save


def run(room,out):
    rows=[]
    for key in ('W30','W44'):
        a=Input(room,key)
        body=a.clips['rapid_squats'][:55,:a.nb].astype(float)
        f=a.body_faces
        # Exclude the mixed transition band.
        moving=(~a.pin)&(a.weight==1)
        pair=[take(out/'serial',key+'_'+t,a.n)[1][:,moving].astype(float)
              for t in ('original','friction_live')]
        for i in range(12,55):
            p=body[i-1]
            tri=p[f]
            v=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
            normal=np.zeros_like(p)
            for j in range(3):
                np.add.at(normal,f[:,j],v)
            tree=cKDTree(p)
            d,index=tree.query(pair[0][i-1])
            gap=np.maximum(d,np.linalg.norm(pair[1][i-1]-p[index],axis=1))
            near=gap<=np.percentile(gap,10)
            ids=index[near]
            norm=normal[ids]
            norm/=np.linalg.norm(norm,axis=1)[:,None]
            for label,x in zip(('original','friction_live'),pair):
                u=x[i,near]-x[i-1,near]-(body[i,ids]-p[ids])
                tang=u-norm*np.sum(norm*u,axis=1)[:,None]
                slip=np.linalg.norm(tang,axis=1)*1000
                assert np.isfinite(slip).all()
                rows.append(dict(item=key,step=i,mode=label,points=len(ids),max_vertex_gap_mm=1000*gap[near].max(),
                                 median_step_mm=np.median(slip),p90_step_mm=np.percentile(slip,90)))
    save(out/'metrics/slip.csv',rows)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
