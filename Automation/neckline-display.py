"""Screen a final display-only correction for visual gaps, distortion and flicker."""
from pathlib import Path
import sys,runpy,ctypes as ct
import numpy as np
root=Path(sys.argv[1])
fn=ct.CDLL(str(root/'neck-display.so')).display
I,P,D=ct.c_int,ct.c_void_p,ct.c_double
fn.argtypes=[I,I,I,P,I,P,I,P,P,P,D,D]
fn.restype=None
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
rows=[]
for p in sorted(Path((root/'All.path').read_text().strip()).glob('Hold-*')):
    body=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
    f=np.fromfile(p/'fit.bin','<i4',offset=8+12*5260).reshape(-1,3)
    edges=np.ascontiguousarray(f[:,:2]+13348)
    mesh=np.load(p/'shirt.npz')
    tri=np.ascontiguousarray(mesh['faces']+13348,dtype='<i4')
    mat=np.fromfile(p/'grain.bin','<f4').reshape(-1,2,2)
    x=np.ascontiguousarray(audit['trace'](p,'neck')[2::3])
    for gap,cap in [(0,0),(.75,.75),(1.5,1.5)]:
        y=x.copy()
        if gap:fn(len(x),x.shape[1],len(body),body.ctypes.data,len(edges),edges.ctypes.data,len(tri),tri.ctypes.data,
                  x.ctypes.data,y.ctypes.data,gap*.1,cap*.1)
        tag='display-'+str(gap)
        y.tofile(p/(tag+'.raw'))
        h,selfhits,skin=audit['check'](p,tag,len(y))
        delta=(y[:,13348:]-x[:,13348:])*10
        q=y[:,tri]
        ratio=np.linalg.norm(mat@(q[:,:,1:]-q[:,:,:1]),axis=-1)
        row=dict(case=p.name,gap_mm=gap,cap_mm=cap,cross_steps=np.count_nonzero(h),peak_cross=h.max(),
                 fold_steps=np.count_nonzero(selfhits),peak_grain_ratio=round(float(ratio.max()),6),
                 mean_changed_vertices=round(float(np.count_nonzero(np.linalg.norm(delta,axis=2)>.001)/len(x)),1),
                 peak_correction_mm=round(float(np.linalg.norm(delta,axis=2).max()),4),
                 peak_change_60hz_mm=round(float(np.linalg.norm(np.diff(delta[3::4],axis=0),axis=2).max()),4))
        print(*row.values(),flush=True)
        rows.append(row)
audit['table'](root/'display.csv',rows)
