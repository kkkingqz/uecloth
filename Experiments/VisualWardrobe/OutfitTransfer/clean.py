"""One-off provenance check for the two S packages from the first V09.6.7 study."""
import sys
from pathlib import Path
import numpy as np
from package_io import Package,SETS,sha
from costs import read,save
from results import stage_stats
from DressedMotion.audit import peak


def compare(root):
    before,after=root/'S_unfiltered',root/'S'
    p,q=[Package(d/'fit/package') for d in (before,after)]
    assert {k for k in p.files if p.files[k]!=q.files[k]}=={'body'}
    a,b=[s.get('body') for s in (p,q)]
    for key in b:
        np.testing.assert_array_equal(a[key],b[key])
    assert sha(before/'live/main/motion/S.bin')==sha(after/'live/main/motion/S.bin')
    print('Excluded',[(k,a[k].shape) for k in a.keys()-b.keys()])
    rows=[]
    for uid in SETS:
        old,new=[d/'live'/(uid+'_fast0') for d in (before,after)]
        row=dict(uid=uid,identical_input=int(sha(old/'source.bin')==sha(new/'source.bin')))
        for k in ('skin','guide','mixed','shown'):
            x,y=[np.load(d/(k+'.npy'),mmap_mode='r') for d in (old,new)]
            row[k+'_mm']=max(peak((l-r)*1000.) for l,r in zip(x,y))
        for label,d in [('before',old),('after',new)]:
            q=stage_stats('S',uid,'display',read(d/'geometry.csv'))
            for k in ('body_frames','self_frames','layer_frames','over','clean','all_clear'):
                row[label+'_'+k]=q[k]
        rows.append(row)
    save(root/'clean.csv',rows)


if __name__=='__main__':
    compare(Path(sys.argv[1]))
