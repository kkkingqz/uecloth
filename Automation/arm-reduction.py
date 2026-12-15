"""Replay a reduced field on the original 696 contact vertices. No simulation feedback."""
import sys,os,subprocess,ctypes as ct,runpy
from pathlib import Path
import numpy as np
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
body,cloth=mesh(29),mesh(21)+696
edges=np.ascontiguousarray(np.unique(np.sort(np.stack((cloth,np.roll(cloth,1,axis=1)),axis=2).reshape(-1,2),axis=1),axis=0),dtype='<i4')
def norm(x):return np.linalg.norm(x,axis=-1)
def hits(x):
    tmp=root/'proxy.f32'
    x.tofile(tmp)
    data=subprocess.check_output([root/'tube-check','sleeve',tmp],env={**os.environ,'OMP_NUM_THREADS':'4'})
    return np.fromstring(data,sep=' ',dtype=int).reshape(-1,3)
def read(p):return np.fromfile(p,'<f4').reshape(601,50,24,3)
def q(x,percent):return round(float(np.percentile(x,percent)),4)
def reduce(h,dr,dc):
    v=h.copy()
    if dc==2:v[:,:,1::2]=.5*(h[:,:,::2]+np.roll(h[:,:,::2],-1,axis=2))
    if dr==2:v[:,1::2]=.5*(v[:,:-1:2]+v[:,2::2])
    return v
rows=[]
for fit in ['sport','close','loose']:
    a=read(old/'arm'/(fit+'-T0.f32'))
    x=read(old/'arm'/(fit+'-T2.f32'))
    y=read(old/(fit+'-T2-view.f32'))
    np.testing.assert_array_equal(a[0],x[0])
    q0=np.load(old/'arm'/(fit+'.npz'))
    rays,weights=q0['normals'],q0['weights']
    angle=np.genfromtxt(old/'arm'/(fit+'-T2.csv'),delimiter=',',names=True)['angle']
    sn,cs=np.sin(angle),np.cos(angle)
    rot=np.array([[cs,sn*0,sn],[sn*0,cs*0+1,sn*0],[-sn,sn*0,cs]]).transpose(2,1,0)
    dirs=rays+(np.einsum('rci,tij->trcj',rays,rot)-rays)*weights[:,:,None]
    delta=x[:,:29]-a[:,:29]
    h=(dirs*delta).sum(-1)/(dirs*dirs).sum(-1)
    assert norm(delta-h[...,None]*dirs).max()<.0001
    depth=np.fromfile(old/'arm/map.bin','<f4').reshape(29,24,5)[:,:,4]
    for dr,dc in [(1,1),(1,2),(2,1),(2,2)]:
        n=((29-1)//dr+1)*(24//dc)
        z=x.copy()
        if n!=696:
            v=np.clip(reduce(h,dr,dc),-depth,.18)
            z[:,:29]=a[:,:29]+dirs*v[...,None]
        error=norm(z[:,:29]-x[:,:29])*10
        frozen=z.copy()
        frozen[:,29:]=y[:,29:]
        before=hits(frozen)
        view=z.copy()
        fn(len(z),1200,len(body),body.ctypes.data,len(edges),edges.ctypes.data,len(cloth),cloth.ctypes.data,
           z.ctypes.data,view.ctypes.data,.15,.15)
        view[:,29]=z[:,29]
        if n==696:np.testing.assert_array_equal(view,y)
        current=hits(view)
        cloth_err=norm(view[:,29:]-y[:,29:])*10
        row=dict(fit=fit,rows=28//dr+1,columns=24//dc,nodes=n,p95_mm=q(error,95),peak_mm=q(error,100),
                 p95_elbow_mm=q(error[:,11:18],95),p95_mobile_mm=q(error[norm(delta)>.01],95),
                 old_view_cross=np.count_nonzero(before[:,0]),updated_view_cross=np.count_nonzero(current[:,0]),
                 skin_fold=np.count_nonzero(current[:,1]),cloth_fold=np.count_nonzero(current[:,2]),
                 peak_cloth_mm=q(cloth_err,100))
        print(*row.values(),flush=True)
        rows.append(row)
table(root/'proxy.csv',rows)
