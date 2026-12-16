"""Apply the 8.6 intersection check to each actual interval. No padding of resumed frames."""
import sys,time,ctypes as ct,multiprocessing as mp
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import *

def jobs7(d):
    return list(csv.DictReader((d/'manifest.csv').open()))
def read7(d,r):
    n,m,_,_=np.fromfile(d/(r['key']+'.bin'),'i',4)
    a=300 if r['source'] else 0
    raw=np.memmap(d/(r['label']+'.bin'),'f','r').reshape(1261-a,3*n+4*m+28)
    return raw,raw[:,:3*n].reshape(-1,n,3),raw[:,3*n:3*n+m],raw[:,3*n+m:3*n+m+7],raw[:,3*n+m+7:3*n+m+28].reshape(-1,7,3),raw[:,-3*m:].reshape(-1,m,3)
def load7(d,r):
    k=r['key'][-1]
    root=ref_path(d)
    if r['key'].startswith('flat'):root=root/'straight'
    s=dict(np.load(root/(k+'.npz')))
    for name in ('pose','full'):
        s[name]=np.memmap(root/(k+'_'+name+'.bin'),'f','r').reshape(1261,-1,3)
    return s
def regions(s):
    def code(k):
        if k in ('upperarm02.L','lowerarm01.L'):return 1
        if k.startswith(('lowerarm','wrist','hand','finger')) and k.endswith('.L'):return 2
        if k.startswith(('upperarm','clavicle','shoulder')) and k.endswith('.L'):return 3
        if k.startswith(('spine','pelvis','root')):return 4
        if k.startswith(('neck','head')):return 5
        return 0
    b=s['indices'][np.arange(len(s['rest'])),s['weights'].argmax(1)]
    z=np.array([code(k) for k in s['labels']],'i')[b]
    return np.ascontiguousarray(np.sort(z[s['faces']],axis=1)[:,1])
def check(args):
    d,r,lib=args
    label=r['label']
    path=d/'observed'/(label+'.npy')
    if path.exists():return
    start=time.monotonic()
    log=d/(label+'.csv')
    while not log.exists() or log.stat().st_size<10000:
        if time.monotonic()-start>2400:raise TimeoutError(label)
        time.sleep(3)
    t=time.monotonic()
    raw,x,z,p,q,y=read7(d,r)
    s=load7(d,r)
    g=np.load(info(d)[r['key']]['fixed_file'])
    tri=np.ascontiguousarray(g['tri'],'i')
    uv=g['uv'][g['panels']].astype(float)
    area=.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
    part=regions(s)
    a=1261-len(raw)
    active=s['active'].astype('i')
    out=np.zeros((len(raw),14))
    local=np.zeros((len(raw),8))
    marks=s['marks'].astype('i')
    for i in range(0,len(raw),32):assert np.isfinite(raw[i:i+32]).all()
    core=ct.CDLL(str(lib))
    header=[x.shape[1],y.shape[1],len(tri),len(s['faces'])]
    def call(fn,nums,arrays):
        assert all(v.flags.c_contiguous for v in arrays)
        fn.argtypes=[ct.c_int]*len(nums)+[ct.c_void_p]*len(arrays)
        fn.restype=None
        fn(*nums,*[v.ctypes.data for v in arrays])
    call(core.motion,header+[len(active),len(raw),raw.shape[1],0],
         [raw,tri,s['faces'],area,s['pose'][a:],s['full'][a:],active,s['mask'],out])
    call(core.regions,header+[len(raw),raw.shape[1]],[raw,tri,s['faces'],part,marks,local])
    assert np.array_equal(out[:,0],local[:,:6].sum(1))
    assert np.isfinite(out).all() and np.isfinite(local).all() and out[:,13].max()<.001
    if not a:assert not out[0,:6].any()
    temp=path.with_suffix('.part.npy')
    np.save(temp,np.column_stack((out,local)))
    temp.rename(path)
    print(label,round(time.monotonic()-t,2),out[:,2].max(),(local[:,1]>0).sum(),local[300-a,6:],flush=True)
if __name__=='__main__':
    d=Path(sys.argv[1])
    (d/'observed').mkdir(exist_ok=True)
    with ProcessPoolExecutor(int(sys.argv[2]),mp_context=mp.get_context('fork')) as pool:
        list(pool.map(check,[(d,r,d/'regions.so') for r in jobs7(d)]))
