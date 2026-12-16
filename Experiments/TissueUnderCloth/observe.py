import ctypes as ct,multiprocessing as mp,time
from concurrent.futures import ProcessPoolExecutor
from records import *

def run(args):
    d,label,lib=args
    key,mode,rep=label.rsplit('_',2)
    band=mode!='moving'
    dest=d/'observed'/(label+'.npy')
    if dest.exists():return
    start=time.monotonic()
    timing=d/(label+('.response.csv' if band else '.csv'))
    while not timing.exists() or timing.stat().st_size<12000:
        if time.monotonic()-start>1800:raise TimeoutError(label)
        time.sleep(2)
    t=time.monotonic()
    raw,x,z,p,q,y=buffers(d,label)
    s=baseline(d,key[-1])
    if band:
        n=0
        tri=np.array([[0,1,2]],'i')
        area=np.ones(1)
    else:
        n=x.shape[1]
        g=np.load(info(d)[key]['fixed_file'])
        tri=np.ascontiguousarray(g['tri'],'i')
        uv=g['uv'][g['panels']].astype(float)
        area=.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
    active=s['active'].astype('i')
    res=np.zeros((1261,14))
    ref=s['full']
    arrays=[raw,tri,s['faces'],area,s['pose'],ref,active,s['mask'],res]
    assert all(a.flags.c_contiguous for a in arrays)
    assert all(a.dtype==typ for a,typ in zip(arrays,'fiidffifd'))
    for i in range(0,1261,64):assert np.isfinite(raw[i:i+64]).all()
    fn=ct.CDLL(str(lib)).motion
    fn.argtypes=[ct.c_int]*8+[ct.c_void_p]*9
    fn.restype=None
    fn(n,y.shape[1],len(tri),len(s['faces']),len(active),1261,raw.shape[1],int(band),*[v.ctypes.data for v in arrays])
    assert np.isfinite(res).all() and res[:,13].max()<.001,(label,res[:,13].max())
    assert np.max(abs(res[:,7]-res[:,8]-res[:,9]))<1e-5
    if mode=='openband':
        assert not res[:,:7].any() and np.max(abs(res[:,10]))<.001
    else:assert not res[0,:6].any()
    np.save(dest,res)
    print(label,round(time.monotonic()-t,2),res.max(0)[:6],flush=True)
if __name__=='__main__':
    d,lib=map(Path,sys.argv[1:3])
    (d/'observed').mkdir(exist_ok=True)
    with ProcessPoolExecutor(int(sys.argv[3]),mp_context=mp.get_context('fork')) as pool:
        list(pool.map(run,[(d,label,lib) for key,m,label,mode in jobs(d) if mode=='moving' or label.endswith('_1')]))
