"""Measurements on the logged skin and cuff, including the recovery interval."""
import sys,subprocess,csv,os
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
arm=Path((root/'arm.path').read_text().strip())

def measure(path):
    x=np.fromfile(path,'<f4').reshape(-1,576,3).astype(float)*10
    u=path.name.startswith('arm')
    if u:x-=[2.3,4.1,3.7]
    assert len(x)==(1200 if u else 720) and np.isfinite(x).all()
    hits=np.fromstring(subprocess.check_output([root/'tube-check','hold',path],env={**os.environ,'OMP_NUM_THREADS':'8'}),sep=' ',dtype=int).reshape(len(x),3)
    np.savetxt(root/(path.stem+'-hits.txt'),hits,fmt='%d')
    s=x[:,:416].reshape(-1,13,32,3)
    c=x[:,416:].reshape(-1,5,32,3)
    r=np.linalg.norm(s[:,:,:,:2],axis=-1)
    dr=r-r[0]
    def volume(p):
        a=p[:,:,:2]
        b=np.roll(a,-1,axis=1)
        return np.trapezoid((a[:,:,0]*b[:,:,1]-a[:,:,1]*b[:,:,0]).sum(1)*.5,dx=10)/1000
    v0=volume(s[0])
    length=np.linalg.norm(c-np.roll(c,1,axis=2),axis=3).sum(2)
    speed=np.linalg.norm(np.diff(x[479:720],axis=0)*240,axis=2)
    vals=[path.stem,*np.count_nonzero(hits,axis=0),hits[:,0].max(),-dr[719].min(),dr[719].max(),
        100*(1-volume(s[719])/v0),abs(dr[-1]).max(),length[719].mean(),c[719,:,:,2].mean(),
        np.sqrt(np.mean(speed[:,:416]**2)),np.sqrt(np.mean(speed[:,416:]**2)),
        np.linalg.norm(c[719,:,:,:2],axis=-1).mean(),np.linalg.norm(c[719,:,:,:2],axis=-1).min()]
    return [round(float(v),4) if isinstance(v,np.floating) else v for v in vals]

with (root/'cuff.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow('name cross_steps skin_self_steps cuff_self_steps peak_cross indent_mm rim_mm volume_loss_pct final_skin_mm perimeter_mm z_mm skin_rms_mm_s cloth_rms_mm_s mean_radius_mm min_radius_mm'.split())
    for p in sorted(arm.glob('arm_*.raw'))+sorted((root/'newton').glob('B01_*.raw')):
        w.writerow(measure(p))
