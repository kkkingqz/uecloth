from pathlib import Path
import sys,csv
import numpy as np
from geometry import read
from prepare import ids,modes,phases,sha,zones
from measure import table,norm
first,second,out=map(Path,sys.argv[1:])
assert sha(first/'trajectory.csv')==sha(second/'trajectory.csv')
rows=[];differences=[]
for k in ids:
    base=np.load(first/(k+'.npz'))
    other=np.load(second/(k+'.npz'))
    for field in base.files:
        if field!='mask':assert np.array_equal(base[field],other[field])
    for key in ('pose','normals'):
        assert sha(first/(k+'_'+key+'.bin'))==sha(second/(k+'_'+key+'.bin'))
    q=np.searchsorted(base['active'],base['marks'])
    old,new=[read(d,k,'full') for d in (first,second)]
    outside=(base['mask'][:,3:5].sum(1)==0)
    assert np.array_equal(old[:,outside],new[:,outside])
    for j,zone in enumerate(zones):
        u,v=old[:,q[j]],new[:,q[j]]
        differences.append(dict(figure=k,zone=zone,peak_diff_mm=10*norm(u-v).max(),
            original=10*norm(u).max(),supported=10*norm(v).max(),mask=other['mask'][q[j],j]))
    for support,d in enumerate((first,second)):
        g=np.load(d/(k+'_geometry.npy'))
        assert g.shape==(1261,8,8)
        for j,m in enumerate(modes):
            pairs,added,lost,volume,flip,strain,_,_=g[:,j].T
            reference=g[0,0,0] if j==0 else g[:,0,0]
            assert np.array_equal(pairs,reference+added-lost)
            at=np.flatnonzero(added)
            rows.append(dict(figure=k,support=support,mode=m,initial=int(pairs[0]),maximum=int(pairs.max()),
                added_frames=len(at),added_peak=int(added.max()),sum_added=int(added.sum()),lost_frames=int(sum(lost>0)),
                first=int(at[0]) if len(at) else -1,last=int(at[-1]) if len(at) else -1,
                flip_frames=int(sum(flip>0)),flip_peak=int(flip.max()),volume_min_ml=volume.min(),volume_max_ml=volume.max(),
                strain_max_pct=100*strain.max(),strain_frame=int(strain.argmax())))
table(out/'geometry.csv',rows)
table(out/'support.csv',differences)
print('support peak change mm',max(r['peak_diff_mm'] for r in differences))
for support in [0,1]:
    for m in modes:
        a=[r for r in rows if r['mode']==m and r['support']==support]
        print(support,m,*[sum(r[k] for r in a) for k in ['added_frames','sum_added','lost_frames','flip_frames']],
              *[round(max(r[k] for r in a),2) for k in ['added_peak','strain_max_pct','volume_max_ml']])
