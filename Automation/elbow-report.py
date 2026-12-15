"""B03/B08 comparison at common output times, independent surface checks."""
import sys,subprocess,os,runpy
from pathlib import Path
import numpy as np
root,archive,cuff=map(Path,sys.argv[1:])
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
rows=[]
smoothing=[]
def read(p):
    x=np.fromfile(p,'<f4').reshape(-1,50,24,3)
    assert np.isfinite(x).all()
    return x
def hits(path,kind):
    out=subprocess.check_output([root/'tube-check',kind,path],env={**os.environ,'OMP_NUM_THREADS':'6'})
    return np.fromstring(out,sep=' ',dtype=int).reshape(-1,3)
def peak(v):
    return round(float(np.max(v)),4)
def norm(v):
    return np.linalg.norm(v,axis=-1)
def rounding(s):
    return round(float(s),4)
def corners(x):
    d=np.diff(x,axis=1)
    d/=norm(d)[...,None]
    angles=np.degrees(np.arccos((d[:,1:]*d[:,:-1]).sum(-1).clip(-1,1)))
    return rounding(np.percentile(angles,95))
def refine(name,x,base,n):
    a=x[:,:n]
    y=np.empty((len(x),2*n-1,*a.shape[2:]),'f4')
    y[:,::2]=a
    linear=(a[:,1:]+a[:,:-1])*.5
    y[:,1::2]=linear
    for method in ['linear','cubic']:
        if method=='cubic':
            # Midpoints of a uniform Catmull-Rom curve with extrapolated end points.
            prev=np.concatenate((2*a[:,:1]-a[:,1:2],a[:,:-1]),axis=1)
            nxt=np.concatenate((a[:,1:],2*a[:,-1:]-a[:,-2:-1]),axis=1)
            y[:,1::2]=linear+(a[:,:-1]+a[:,1:]-prev[:,:-1]-nxt[:,1:])*(1/16)
        test=root/(name+'-'+method+'.f32')
        np.concatenate((y,x[:,n:]),axis=1).tofile(test)
        h=hits(test,'elbow-refined' if n==29 else 'cuff-refined')
        smoothing.append(dict(name=name,method=method,steps=len(x),cross=np.count_nonzero(h[:,0]),
            added=np.count_nonzero((base[:,0]==0)&(h[:,0]>0)),cleared=np.count_nonzero((base[:,0]>0)&(h[:,0]==0)),
            new_skin_folds=np.count_nonzero((base[:,1]==0)&(h[:,1]>0)),max_change_mm=peak(10*norm(y[:,1::2]-linear)),
            p95_turn_original_deg=corners(a),p95_turn_deg=corners(y)))
def measure(path,name,reference,source,external=False):
    x=read(path)
    full=hits(path,'sleeve')
    if external:
        assert len(x)==2401
        x=x[::4]
        h=full[::4]
    else:h=full
    assert len(x)==len(reference)==601
    np.savetxt(root/(name+'-hits.txt'),full,fmt='%d')
    if external or name.endswith('T0'):
        np.testing.assert_allclose(x[:,:29],reference[:,:29],atol=2.e-5,rtol=0)
        np.testing.assert_allclose(x[:,29],reference[:,29],atol=2.e-5,rtol=0)
    angle=np.genfromtxt(source/'close-FPS60.csv',names=True,delimiter=',')['angle'] if source!=root/'arm' else np.genfromtxt(source/'sport-T0.csv',names=True,delimiter=',')['angle']
    angle+=np.load(source/'close.npz')['angle']
    axis=np.stack([np.sin(angle),angle*0,np.cos(angle)],axis=1)
    rel=10*((reference[:,24]-x[:,-1]).mean(1)*axis).sum(1)
    v=np.diff(x[480:,29:],axis=0)*600
    delta=x[:,:29]-reference[:,:29]
    rays=np.load(source/'close.npz')['normals'] if source==arm else None
    weights=np.load(source/'close.npz')['weights']
    sn,cs=np.sin(angle-angle[0]),np.cos(angle-angle[0])
    rot=np.array([[cs,sn*0,sn],[sn*0,cs*0+1,sn*0],[-sn,sn*0,cs]]).transpose(2,1,0)
    dirs=None if rays is None else rays+(np.einsum('rci,tij->trcj',rays,rot)-rays)*weights[:,:,None]
    dis=np.zeros(delta.shape[:-1]) if dirs is None else 10*(dirs*delta).sum(-1)/norm(dirs)
    perimeter=norm(x[:,29:]-np.roll(x[:,29:],1,axis=2)).sum(2)*10
    row=dict(case=name,cross=np.count_nonzero(h[:,0]),slow_cross=np.count_nonzero(h[60:211,0]),fast_cross=np.count_nonzero(h[240:296,0]),
             rest_cross=np.count_nonzero(h[480:,0]),skin_self=np.count_nonzero(h[:,1]),cloth_self=np.count_nonzero(h[:,2]),
             peak_pairs=h[:,0].max(),slow_mm=rounding(rel[140]-rel[60]),fast_mm=rounding(rel[266]-rel[240]),return_mm=rounding(rel[-1]-rel[60]),
             max_in_mm=peak(-dis),max_out_mm=peak(dis),peak_inner_elbow_mm=peak(-dis[:,11:18]),
             p95_in_mm=rounding(np.percentile(np.maximum(0,-dis[:,4:25]),95)),end_hem_mm=rounding(perimeter[-1,-1]),
             rms_mm_s=rounding(np.sqrt(np.mean(norm(v)**2))),full_states=len(full),full_cross=np.count_nonzero(full[:,0]))
    print(*row.values(),flush=True)
    rows.append(row)
    if name.endswith(('T2','D2')):refine(name,x,h,29)
arm=root/'arm'
rigid=read(arm/'sport-T0.f32')
for p in sorted(arm.glob('*-T?.f32')):
    measure(p,p.stem,rigid,arm)
for p in sorted((root/'display').glob('*-T[12].f32')):
    reference=read(arm/(p.stem[:-1]+'0.f32'))
    np.testing.assert_array_equal(read(p)[:,29:],reference[:,29:])
    measure(p,p.stem.replace('-T','-D'),reference,arm)
for size in [169,180,200]:
    p=cuff/f'arm_{size}_2.raw'
    x=np.fromfile(p,'<f4').reshape(1200,18,32,3)
    refine('cuff-'+str(size),x,hits(p,'hold'),13)
table(root/'smooth.csv',smoothing)
table(root/'arm.csv',rows)
old=archive/'fixed'
ref=read(old/'close-FPS60.f32')
measure(old/'close-FPS60.f32','original-Chaos',ref,old)
measure(root/'newton/B03_close.raw','original-Newton',ref,old,True)
measure(root/'newton/B03_A_sport.raw','A-sport-Newton',rigid,arm,True)
table(root/'arm.csv',rows)
