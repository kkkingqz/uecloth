"""Offline control. Drop alternate lift columns without changing or refitting any shape."""
from pathlib import Path
import sys
import numpy as np
from model import Model, table, norm, rotate
from common import tracks
from shape import Probe


def compare(p,a,o,k):
    m=Model(p,a,k)
    probe=Probe(o,m)
    offsets=np.load(o/'turn'/k/'offsets.npy')
    rows=[]
    for clip,poses,blend in tracks(m.folder,1):
        if clip not in ('arms_up','bend_arms'):
            continue
        values=[]
        if clip=='arms_up':
            also = ('diagonal', np.array([m.pose(38*l,113*l) for _,l in blend]), np.repeat(blend[:,1:],2,1))
        for name,transforms,params in ([(clip,poses,blend),also] if clip=='arms_up' else [(clip,poses,blend)]):
            cache={}
            for frame,(pose,(b,l)) in enumerate(zip(transforms,params)):
                key=(b,l)
                if key not in cache:
                    skin=m.skin(pose)
                    base,r=m.patch(skin)
                    shirts=[]
                    for steps in (1,2,4,8):
                        idx=min(int(l*steps),steps-1)
                        frac=l*steps-idx
                        d=offsets[:,:,::8//steps]
                        shift=(1-frac)*d[:,:,idx]+frac*d[:,:,idx+1]
                        shirts.append(base+rotate((1-b)*shift[:,0]+b*shift[:,1],r))
                    stats=[]
                    for x,s in zip(shirts,probe.test(skin,*shirts)):
                        err=norm(x-shirts[-1])*10
                        stats.append(dict(hits=int(s[0]),folds=int(s[1]),depth=s[2],
                                          ratio=m.g.limits(x)[0],err95=np.percentile(err,95),peak=err.max()))
                    cache[key]=stats
                for cols,data in zip((2,3,5,9),cache[key]):
                    values.append(dict(body=k,clip=name,frame=frame,columns=cols,**data))
            for cols in (2,3,5,9):
                sample=[v for v in values if v['columns']==cols and v['clip']==name]
                rows.append(dict(body=k,clip=name,columns=cols,frames=len(sample),
                                 contact=sum(v['hits']>0 for v in sample),folds=sum(v['folds']>0 for v in sample),
                                 over=sum(v['ratio']>1 for v in sample),
                                 **{s:round(max(v[s] for v in sample),5) for s in ('ratio','depth','err95','peak')}))
    table(o/f'{k}_reduced.csv',rows)


if __name__=='__main__':
    p,a,o,k=sys.argv[1:]
    compare(Path(p),Path(a),Path(o),k)
