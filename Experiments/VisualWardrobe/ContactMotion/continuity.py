"""Check continuous spring playback against V02.5 Seek and the V03.4 static fields."""
import sys
from pathlib import Path
import numpy as np
from layers import Data, Pose, lab, save, length, DEPTH
sys.path.insert(0,str(lab/'TissueLab'))
from timing import snap


def compare(data,prior):
    body=data.body
    keys=(prior/'pack/clips.txt').read_text().splitlines()
    rows=[]
    for s in np.fromfile(prior/'full'/(body+'.bin'),dtype=snap):
        clip=keys[s['clip']]
        if clip not in ('fast','reach'):
            continue
        current=data.read(clip)[s['frame']]
        np.testing.assert_array_equal(current['m'],s['m'])
        np.testing.assert_array_equal(current['base'],s['base'])
        dif=length(10*(current['layers'][1:]-s['delta'][:2]))
        rows.append(dict(body=body,clip=clip,frame=s['frame'],base_mm=dif[0].max(),strong_mm=dif[1].max()))
    return rows


def stationary(data,cache):
    rows=[]
    shot=data.read('stand')[0]
    pose=Pose(data,shot)
    assert not pose.base.any() and not pose.strong.any()
    for zone,depth in DEPTH.items():
        p=pose.patch(zone,0)
        delta=p.shape(depth,0)[0]
        y=pose.x.copy()
        y[p.ids]+=delta
        old=pose.x.copy()
        with np.load(cache/(data.body+'_'+zone+'.npz')) as a:
            i,=np.flatnonzero((a['offset_mm']==0)&(a['request_mm']==depth))
            l,r=a['starts'][i:i+2]
            old[a['ids'][l:r]]+=a['delta_mm'][l:r]
        rows.append(dict(body=data.body,zone=zone,max_change_mm=length(y-old).max()))
    return rows


if __name__=='__main__':
    dest,prior,cache,*args=map(Path,sys.argv[1:])
    rows=[]; stats=[]
    for body in 'SBT':
        data=Data(body,*args)
        rows+=compare(data,prior)
        stats+=stationary(data,cache)
    assert len(rows)==21 and len(stats)==12
    save(dest/'playback.csv',rows)
    save(dest/'standing.csv',stats)
