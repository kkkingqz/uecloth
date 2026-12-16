"""All frames, original UE outputs. Extra counts are checked against the existing observer."""
import sys
sys.path.insert(0,'Experiments/FitCacheMotion')
from geo import *
def regions9(g,s):
    h=g['uv'][g['panels'],1].mean(1)
    cut=np.where(h<6,0,np.where(h<20,1,2)).astype('i')
    bone=s['indices'][np.arange(len(s['rest'])),s['weights'].argmax(1)]
    side=np.array([0 if not k.startswith(('upperleg','lowerleg','foot','toe')) else
                   1 if k.endswith('.L') else 2 for k in s['labels']],'i')[bone[s['faces']]]
    return cut,np.ascontiguousarray(np.sort(side,axis=1)[:,1])
def measure(args):
    d,r=args
    name=r['label']
    dest=d/'observed'/(name+'.npy')
    if dest.exists():return
    log=d/(name+'.csv')
    t=time.monotonic()
    while not log.exists() or log.stat().st_size<10000:
        if time.monotonic()-t>2400:raise TimeoutError(name)
        time.sleep(2)
    start=time.monotonic()
    raw,x,z,p,q,y=read7(d,r)
    s=load7(d,r)
    g=dict(np.load(info(d)[r['key']]['fixed_file']))
    tri=g['tri']
    uv=g['uv'][g['panels']]
    area=.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
    cut,side=regions9(g,s)
    core=ct.CDLL(str(d/'regions.so'))
    header=[x.shape[1],y.shape[1],len(tri),len(s['faces'])]
    def call(fn,nums,arrays,types):
        assert all(a.flags.c_contiguous for a in arrays)
        assert [a.dtype for a in arrays]==[np.dtype(k) for k in types]
        fn.argtypes=[ct.c_int]*len(nums)+[ct.c_void_p]*len(arrays)
        fn.restype=None
        fn(*nums,*[v.ctypes.data for v in arrays])
    assert len(raw)==1261
    for i in range(0,len(raw),64):assert np.isfinite(raw[i:i+64]).all()
    out=np.zeros((len(raw),14))
    local=np.zeros((len(raw),10))
    call(core.motion,header+[len(s['active']),len(raw),raw.shape[1],0],
         [raw,tri,s['faces'],area,s['pose'],s['full'],s['active'].astype('i'),s['mask'],out],'fiidffifd')
    call(core.sections,header+[len(raw),raw.shape[1]],[raw,tri,s['faces'],cut,side,local],'fiiiid')
    for i in (0,3):assert np.array_equal(out[:,0],local[:,i:i+3].sum(1))
    assert np.array_equal(out[:,2],local[:,7:].max(1))
    assert not out[0,:6].any() and np.isfinite(out).all() and out[:,13].max()<.001
    assert abs(out[:,7]-out[:,8]-out[:,9]).max()<1e-5
    temp=dest.with_suffix('.part.npy')
    np.save(temp,np.column_stack((out,local)))
    temp.rename(dest)
    print(name,round(time.monotonic()-start,2),out[:,2].max(),(out[:,0]>0).sum(),flush=True)
if __name__=='__main__':
    d=Path(sys.argv[1])
    (d/'observed').mkdir(exist_ok=True)
    with ProcessPoolExecutor(int(sys.argv[2]),mp_context=mp.get_context('fork')) as pool:
        list(pool.map(measure,[(d,r) for r in jobs7(d)]))
