"""Check current vs previous sample, all frames and repeats."""
import numpy as np
from pathlib import Path
import sys
from prepare import lengths,write,fresh

cache,run=map(Path,sys.argv[1:])
out=fresh('Chaos_34_post_step_signal')
p=np.genfromtxt(run/'signal.csv',names=True,delimiter=',').reshape(3,91)
lines=np.load(cache/'34_lines.npy')
rows=[]
for rep,d in enumerate(p,1):
    frames=np.fromfile(run/f'trace_{rep}.bin','f').reshape(91,2788,3)
    z=lengths(frames,lines).max(1)
    before=abs(d['pre_mm'][1:]-d['post_mm'][:-1]).max()
    after=abs(d['post_mm']-z).max()
    assert np.isfinite(z).all() and before==0 and np.allclose(d['post_mm'],z,rtol=1e-6)
    row=dict(rep=rep,pre_vs_previous_mm=before,post_vs_trace_mm=after,
             changes=np.count_nonzero(np.diff(z)),min_mm=z.min(),max_mm=z.max(),substeps=int(d['substeps'][-1]))
    for k in ('read_us','measure_us','step_ms'):
        for q in (50,95,99):row[k+str(q)]=np.percentile(d[k][1:],q)
    rows.append(row)
write(out/'signal.csv',rows)
