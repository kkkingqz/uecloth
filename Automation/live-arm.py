"""Live T2 controls in paired Chaos runs. Apply the same visible correction after capture."""
from pathlib import Path
import ctypes as ct,sys,os,runpy,subprocess
import numpy as np
from sleeve_display import spread,norm,metric,principal_strain
root,old=map(Path,sys.argv[1:])
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
fn=ct.CDLL(str(root/'neck-display.so')).display
I,P,D=ct.c_int,ct.c_void_p,ct.c_double
fn.argtypes=[I,I,I,P,I,P,I,P,P,P,D,D]
fn.restype=None
def mesh(n):
    a=np.arange((n-1)*24,dtype='<i4')
    b=a-a%24+(a+1)%24
    return np.column_stack((a,b,b+24,a,b+24,a+24)).reshape(-1,3)
body,cloth=mesh(57),mesh(21)+1368
edges=np.ascontiguousarray(np.unique(np.sort(np.stack((cloth,np.roll(cloth,1,axis=1)),axis=2).reshape(-1,2),axis=1),axis=0),dtype='<i4')
def hits(p,mode):
    data=subprocess.check_output([root/'tube-check',mode,p],env={**os.environ,'OMP_NUM_THREADS':'4'})
    return np.fromstring(data,sep=' ',dtype=int).reshape(601,3)
def read(p):
    x=np.fromfile(p,'<f4').reshape(601,50,24,3)
    assert np.isfinite(x).all()
    return x
def q(x,p=100):return round(float(np.percentile(x,p)),4)
def view(x):
    y=np.empty((601,78,24,3),'f4')
    y[:,0:57:2]=x[:,:29]
    a=np.pad(x[:,:29],((0,0),(1,1),(0,0),(0,0)),mode='reflect',reflect_type='odd')
    y[:,1:57:2]=(9*(a[:,1:-2]+a[:,2:-1])-a[:,:-3]-a[:,3:])/16
    y[:,57:]=x[:,29:]
    z=y.copy()
    fn(601,1872,len(body),body.ctypes.data,len(edges),edges.ctypes.data,len(cloth),cloth.ctypes.data,
       y.ctypes.data,z.ctypes.data,.15,.15)
    z[:,57]=y[:,57]
    z[:,57:]=y[:,57:]+spread(z[:,57:]-y[:,57:])
    return z
rows=[]
for fit in ('sport','close','loose'):
    rig=read(old/'arm'/(fit+'-T0.f32'))
    name=fit+'-T2.f32'
    for label,count in [('full',696),('reduced',348),('repeat',348)]:
        p=root/label/'arm'
        assert f'TRP_SLEEVE_CONTROLS {fit}-T2 {count}' in (p/'run.log').read_text()
        x=read(p/name)
        if label=='full':
            full=x
            ref=read(old/'arm'/name)
        elif label=='reduced':
            half=x
            ref=full
        else:ref=half
        np.testing.assert_array_equal(ref[0],x[0])
        raw=hits(p/name,'sleeve')
        out=root/label/(fit+'-spread.f32')
        visible=view(x)
        visible.tofile(out)
        tri=cloth-1368
        raw_mesh=x[:,29:].reshape(601,504,3).astype(float)
        display_mesh=visible[:,57:].reshape(601,504,3).astype(float)
        _,_,strain=principal_strain(metric(raw_mesh,tri),metric(display_mesh,tri))
        if label!='repeat':
            key='smooth' if label=='full' else 'spread'
            np.save(root/(fit+'-'+key+'-strain.npy'),strain.astype('<f4'))
        shown=hits(out,'elbow-refined')
        delta=norm(x-ref)*10
        angle=np.genfromtxt(p/(fit+'-T2.csv'),names=True,delimiter=',')['angle']
        angle+=np.load(p/(fit+'.npz'))['angle']
        axis=np.stack([np.sin(angle),angle*0,np.cos(angle)],axis=1)
        rel=10*((rig[:,24]-x[:,-1]).mean(1)*axis).sum(1)
        speed=600*norm(np.diff(x[480:,29:],axis=0))
        row=dict(fit=fit,run=label,nodes=count,vs={'full':'prior','reduced':'full','repeat':'reduced'}[label],
            skin_p95_mm=q(delta[:,:29],95),skin_max_mm=q(delta[:,:29]),cloth_p95_mm=q(delta[:,29:],95),
            cloth_max_mm=q(delta[:,29:]),peak_skin_motion_mm=q(10*norm(x[:,:29]-rig[:,:29])),
            slow_mm=q(rel[140]-rel[60]),fast_mm=q(rel[266]-rel[240]),rms_mm_s=q(np.sqrt(np.mean(speed**2))),print_max_pct=q(strain),print_p99_pct=q(strain,99))
        for mode,h in [('raw',raw),('display',shown)]:
            row.update({mode+'_'+k:int(np.count_nonzero(v)) for k,v in zip(['cross','skin','cloth'],h.T)})
        rows.append(row)
        print(*row.values(),flush=True)
table(root/'arm.csv',rows)
