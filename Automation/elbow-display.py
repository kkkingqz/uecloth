"""Transfer the shirt display pass to recorded sleeve geometry and quantify seam drift."""
import sys,runpy,ctypes as ct,subprocess,os
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
fn=ct.CDLL(str(root/'neck-display.so')).display
I,P,D=ct.c_int,ct.c_void_p,ct.c_double
fn.argtypes=[I,I,I,P,I,P,I,P,P,P,D,D]
fn.restype=None
def tube(n):
    a=np.arange((n-1)*24,dtype='<i4')
    b=a-a%24+(a+1)%24
    return np.column_stack((a,b,b+24,a,b+24,a+24)).reshape(-1,3)
def read(path):
    a=np.fromfile(path,'<f4').reshape(-1,1200,3)
    assert len(a)==601 and np.isfinite(a).all()
    return a
def measure(path,refined=False):
    out=subprocess.check_output([root/'tube-check','elbow-refined' if refined else 'sleeve',path],env={**os.environ,'OMP_NUM_THREADS':'6'})
    return np.fromstring(out,sep=' ',dtype=int).reshape(-1,3)
def contacts(n):
    cloth=tube(21)+n*24
    edges=np.unique(np.sort(np.stack((cloth,np.roll(cloth,1,axis=1)),axis=2).reshape(-1,2),axis=1),axis=0)
    return tube(n),cloth,np.ascontiguousarray(edges,dtype='<i4')
def norm(x):return np.linalg.norm(x,axis=-1)
rows=[]
for fit in ['sport','close','loose']:
    ref=read(root/'arm'/(fit+'-T0.f32'))
    for mode in ['T0','T2','D2','smooth']:
        smooth=mode=='smooth'
        body,cloth,edges=contacts(57 if smooth else 29)
        offset=24*(57 if smooth else 29)
        path=root/('display' if mode=='D2' else 'arm')/(fit+'-'+mode.replace('D','T')+'.f32')
        if smooth:
            path=root/(fit+'-T2-cubic.f32')
            x=np.fromfile(path,'<f4').reshape(601,offset+504,3)
        else:x=read(path)
        y=x.copy()
        fn(len(x),x.shape[1],len(body),body.ctypes.data,len(edges),edges.ctypes.data,len(cloth),cloth.ctypes.data,
           x.ctypes.data,y.ctypes.data,.15,.15)
        # The support ring is fixed in the simulation and in the view.
        y[:,offset:offset+24]=x[:,offset:offset+24]
        name=fit+'-'+mode
        dest=root/(name+'-view.f32')
        y.tofile(dest)
        raw,view=measure(path,smooth),measure(dest,smooth)
        np.savetxt(root/(name+'-view-hits.txt'),view,fmt='%d')
        d=(y[:,offset:]-x[:,offset:])*10
        a,b=edges.T
        ratio=norm(y[:,a]-y[:,b])/norm(x[:,a]-x[:,b])
        row=dict(name=name,raw=np.count_nonzero(raw[:,0]),view=np.count_nonzero(view[:,0]),
            added=np.count_nonzero((raw[:,0]==0)&(view[:,0]>0)),fold_frames=np.count_nonzero(view[:,2]),
            peak_displacement_mm=round(float(norm(d).max()),4),peak_step_mm=round(float(norm(np.diff(d,axis=0)).max()),4),
            peak_extra_edge_pct=round(float(100*(ratio.max()-1)),2))
        print(*row.values(),flush=True)
        rows.append(row)
table(root/'sleeve-display.csv',rows)
