"""Check the release series for completeness and agreement with 8.1 / 8.2 inputs."""
from pathlib import Path
import csv,sys,json
from collections import Counter
import numpy as np

def read(p):
    with p.open() as f:return list(csv.DictReader(f))
out,diag,pre=map(Path,sys.argv[1:])
trials=read(out/'trials.csv')
volume=read(out/'volume.csv')
body={r['id']:int(r['pairs']) for r in read(Path('Docs/Reports/BodySizePanel/surface.csv'))}
fitting=read(Path('Docs/Reports/GarmentOpening/comparison.csv'))
ready={r['case'] for r in fitting if r['bounded']}
missing={r['case'] for r in fitting if not r['bounded']}
assert len(ready)==72 and len(missing)==8
assert {r['case'] for r in read(pre/'pre.csv')}==missing
assert len(trials)==len(volume)==645
seen=set()
for r,v in zip(trials,volume):
    k=r['case']
    label='_'.join([k,r['start'],r['mode'],r['rep']])
    assert label==v['label'] and label not in seen
    seen.add(label)
    assert body[k[-1]]==float(r['baseline'])
    assert k in ready
    if r['mode']!='1':assert r['start']=='bounded' and k[-1] in 'ABHLSTEQ'
    if r['mode']=='0':
        assert float(v['volume_ml'])==float(r['indent'])==float(r['gained'])==0
        assert float(r['body_end'])==float(r['hard_end'])
    else:assert float(v['volume_ml'])>=0
    p=diag/('pairs' if r['mode']=='1' else 'depth')
    a=np.load(p/(label+'.npz'))
    mat=a['frames']
    assert mat.shape==(331,9) and np.isfinite(mat).all() and not mat[0,:6].any()
    assert np.count_nonzero(mat[:,0])==int(float(r['body_frames']))
    assert np.isclose(mat[:,2].max(),float(r['depth_max']),atol=1e-5)
    assert np.isclose(a['indent'][-1],float(r['indent']),atol=1e-5)
print('trials, frames, modes',len(seen),331*len(seen),Counter(r['mode'] for r in trials))
print('end recheck disagreements',*[sum(float(r[k])!=0 for r in trials) for k in ['diff_body','diff_cloth','diff_tissue']])
