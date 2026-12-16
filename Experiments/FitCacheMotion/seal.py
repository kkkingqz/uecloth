"""Bind rest checkpoints to the exact solver, inputs and motion. Validate the exported surface."""
import json,csv,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import sha,buffers
d=Path(sys.argv[1])
module=sha(Path('Binaries/Linux/libUnrealEditor-TRPCylinder.so'))
assert module==(d/'inputs.sha256').read_text().split()[0]
count=0
for r in csv.DictReader((d/'manifest.csv').open()):
    if r['action']!='savefit':continue
    label=r['label']
    path=d/(label+'.rest')
    if not path.exists():continue
    size=np.fromfile(d/(r['key']+'.bin'),'i',4)
    n,b=size[:2]
    if path.stat().st_size!=4*(4+6*n+4*b+28):continue
    raw=d/(label+'.bin')
    stride=3*n+4*b+28
    if not raw.exists() or raw.stat().st_size<301*stride*4:continue
    with path.open('rb') as f:
        assert np.array_equal(np.fromfile(f,'i',4),[87,300,n,b])
        x,v=np.fromfile(f,'f',6*n).reshape(2,-1)
        y=np.fromfile(f,'f',3*b)
        depth=np.fromfile(f,'f',b)
        signal=np.fromfile(f,'f',28)
    assert np.isfinite(v).all() and not signal[7:].any()
    assert np.array_equal(np.r_[x,depth,signal,y],np.fromfile(raw,'f',stride,offset=300*stride*4))
    data=dict(hash=sha(path),fingerprint=r['fingerprint'],module=module,
              motion=sha(d/(r['key']+r['rep']+'.input')),bytes=path.stat().st_size)
    out=d/(label+'.json')
    if out.exists():assert json.loads(out.read_text())==data
    else:out.write_text(json.dumps(data,sort_keys=True))
    count+=1
print(count,'of 27 checkpoints verified')
