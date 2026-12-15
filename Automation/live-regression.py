"""Quantify changes in the previous 32-column forearm test and within-module rerun."""
import sys,os,runpy,subprocess
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
old=Path((root/'forearm-origin.txt').read_text().strip()).parent
a,b=[Path((root/file).read_text().strip()) for file in ['forearm.path','forearm-repeat.path']]
rows=[]
for p in sorted(a.glob('arm_*.raw')):
    assert (old/'forearm.bin').read_bytes()==(a/'forearm.bin').read_bytes()==(b/'forearm.bin').read_bytes()
    x,y,z=[np.fromfile(t/p.name,'<f4').reshape(1200,576,3) for t in (a,old,b)]
    for key,u,new in [('previous',y,a),('repeat',z,b)]:
        delta=10*np.linalg.norm(x-u,axis=2)
        data=subprocess.check_output([root/'tube-check','hold',new/p.name],env={**os.environ,'OMP_NUM_THREADS':'4'})
        hits=np.fromstring(data,sep=' ',dtype=int).reshape(1200,3)
        rows.append(dict(name=p.stem,vs=key,p95_mm=round(float(np.percentile(delta,95)),5),
             max_mm=round(float(delta.max()),5),cross=np.count_nonzero(hits[:,0]),
             skin_self=np.count_nonzero(hits[:,1]),cloth_self=np.count_nonzero(hits[:,2])))
assert len(rows)==18
table(root/'regression.csv',rows)
