"""Offline checks for full-body pressure experiments and reduced skin."""
import csv
from pathlib import Path
import re
import subprocess
import sys
import time
import numpy as np

root=Path(sys.argv[1]).resolve()
n=13348
base=root/'BandsCore'
tri=np.fromfile(base/'whole.bin','<i4',26692*3,offset=8+16*n).reshape(-1,3)
def trace(d,name):
    x=np.memmap(d/name,'<f4','r').reshape(721,-1,3)
    assert np.isfinite(x).all()
    return x

def times(d):
    values=re.findall('TRP_WHOLE contact=[01] time=([0-9.]+)',(d/'run.log').read_text())
    assert len(values)==2
    return list(map(float,values))

def volume(mesh):
    a,b,c=mesh[:n].astype(float)[tri].transpose(1,0,2)
    return ((a*np.cross(b,c)).sum()/6)

def gap(d,x):
    p=x[0,n+320:n+480].reshape(5,32,3).mean(1)
    axis=p[-1]-p[0]
    axis/=np.linalg.norm(axis)
    q=x[0,:n]-p[2]
    mask=(abs(q@axis)<10)&(np.linalg.norm(q-(q@axis)[:,None]*axis,axis=1)<5)
    skin=tri[mask[tri].any(1)]
    a=np.arange(128)
    b=a-a%32+(a+1)%32
    cloth=np.stack([a,b,b+32,a,b+32,a+32],1).reshape(-1,3)+n+320
    ids,idx=np.unique(np.r_[skin,cloth].ravel(),return_inverse=True)
    tmp=d/'forearm.mesh'
    with tmp.open('wb') as f:
        np.array([len(ids),len(skin),len(cloth),len(x)],'<i4').tofile(f)
        idx.astype('<i4').tofile(f)
        x[:,ids].astype('<f4').tofile(f)
    out=d/'gap.csv'
    with out.open('w') as f: subprocess.run([root/'gap',tmp],stdout=f,check=True)
    tmp.unlink()
    data=np.loadtxt(out,delimiter=',')
    return data[:,1].min()

def lift(d,ref,x):
    # Transfer the contact delta to detailed skin. The cloth remains as
    # simulated against the reduced mesh. No clearance correction afterwards.
    links=np.load(d/'transfer.npz')['projection']
    result=np.empty_like(ref,subok=False)
    free=trace(d,'control.raw')
    start=time.perf_counter()
    for i in range(721):
        result[i,:n]=ref[i,:n]+(x[i,:-640]-free[i,:-640])[links]
        result[i,n:]=x[i,-640:]
    elapsed=time.perf_counter()-start
    full=trace(base,'belt.raw')
    active=np.fromfile(base/'whole.bin','<f4',n*4,offset=8).reshape(-1,4)[:,3]>0
    errors=10*np.linalg.norm((result[:,:n]-full[:,:n])[:,active],axis=2)
    print(d.name,'projection sec',elapsed,'mobile errors mm',errors.mean(),np.percentile(errors,95),errors.max())
    result.tofile(d/'transfer.raw')
    with (d/'bands.csv').open('w') as f:
        subprocess.run([root/'bandcheck',d/'transfer.raw'],cwd=base,stdout=f,check=True)
    return result

with (root/'bands.csv').open('w') as output:
    w=csv.writer(output)
    w.writerow(['name','control_s','loaded_s','belt_frames','cuff_frames','thigh_frames','self_frames',
                'cuff_gap_mm','loss_90_ml','loss_540_ml','loss_720_ml','cuff_difference_mm'])
    for d in sorted(root.glob('Bands*')):
        if not (d/'SHA256SUMS').is_file(): continue
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=d,check=True)
        x=trace(d,'belt.raw')
        if 'Sparse' in d.name:
            ref=trace(base,'control.raw')
            x=lift(d,ref,x)
        else:
            ref=trace(d,'control.raw')
        diff=np.linalg.norm(x[:,n+320:n+480]-trace(base,'belt.raw')[:,n+320:n+480],axis=2)
        data=np.loadtxt(d/'bands.csv',delimiter=',')
        assert data.shape==(721,7)
        losses=[volume(ref[i])-volume(x[i]) for i in (90,540,720)]
        w.writerow([d.name,*times(d),*np.count_nonzero(data[:,:3],axis=0),np.any(data[:,3:],1).sum(),
                    round(gap(d,x),4),*np.round(losses,3),round(float(diff.max()*10),3)])
