"""Lossless bind transforms and compact modal recordings. Check against every UE frame."""
import base64,json,sys,hashlib,shutil
from pathlib import Path
import numpy as np
from prepare import ids,zones,modes
from geometry import read
orig,elbow,root=map(Path,sys.argv[1:])
d=root/'review'
(d/'data').mkdir(parents=True,exist_ok=True)
for name in ('index.html','surface.js','player.js'):
    p=Path(__file__).parent/name
    if p.exists():shutil.copy(p,d)
def encode(x,fmt):
    return base64.b64encode(np.ascontiguousarray(x,fmt).tobytes()).decode()
def save(k):
    s=np.load(orig/(k+'.npz'))
    b=np.load(elbow/(k+'.npz'))
    a=s['active']
    active_mark=np.searchsorted(a,s['marks'])
    mats=s['matrices']
    unique={}
    codes=[]
    for j in range(mats.shape[1]):
        h=hashlib.sha256(mats[:,j].tobytes()).digest()
        if h not in unique:unique[h]=j
        codes.append(list(unique).index(h))
    mapping=np.asarray(codes)[s['indices']]
    transforms=mats[:,list(unique.values())]
    assert np.array_equal(mats,transforms[:,codes])
    result=dict(rest=encode(s['rest'],'d'),bones=encode(mapping,'B'),weights=encode(s['weights'],'f'),
                matrix=encode(transforms,'d'),nb=len(unique),tri=encode(s['faces'],'H'),marks=s['marks'].tolist(),
                active=encode(a,'H'),original=encode(s['mask'],'f'),support=encode(b['mask'],'f'),signals={})
    # The surface field is linear in seven recorded displacement vectors until projection.
    for m in modes[1:]:
        if m=='normal':continue
        offsets=read(orig,k,m)
        q=np.einsum('ij,fjk->fik',np.linalg.inv(s['mask'][active_mark].astype(float)),offsets[:,active_mark])
        result['signals'][m]=encode(q,'d')
        for path,mask in [(orig,s['mask']),(elbow,b['mask'])]:
            desired=read(path,k,m)
            for i in range(0,len(q),120):
                approx=mask@q[i:i+120]
                assert abs(approx-desired[i:i+120]).max()<1.e-5
    (d/'data'/(k+'.js')).write_text('loadFigure('+json.dumps(k)+','+json.dumps(result,separators=(',',':'))+')\n')
    print(k,len(unique),flush=True)
for k in ids:save(k)
