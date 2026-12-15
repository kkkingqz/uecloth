"""Self-contained replay. The first sample is step 1 and the others are steps 8,16,...,1200."""
import sys,base64
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
p=Path((root/'arm.path').read_text().strip())
frames=[]
for size in [169,180,200]:
    for mode in [0,1,2]:
        x=np.fromfile(p/f'arm_{size}_{mode}.raw','<f4').reshape(1200,576,3)
        q=np.rint((x[np.r_[0,7:1200:8]]-[.23,.41,.37])*1000)
        assert np.max(abs(q))<32768 and len(q)==151
        frames.append(q)
data=np.array(frames,dtype='<i2')
encoded=base64.b64encode(data.tobytes()).decode()
template=Path(__file__).with_suffix('.html').read_text()
(root/'Anny-A-Forearm.html').write_text(template.replace('DATA_HERE',encoded))
