"""Offline W21 independent mesh checks, including the exact held and released vertices."""
from pathlib import Path
from types import SimpleNamespace
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import numpy as np
from scipy.spatial import cKDTree
from DressedMotion.audit import read,save,contacts,KEYS,peak,strain,length,smooth
from drive import Equipped
from package_io import Package
from restore import reconstruct
from catalog import item,patterns
from cloth_filter import Surface
from lite import cheap
from StrapTransfer.load_case import mask,Pull

def unit(x):
    return x/np.maximum(length(x)[:,None],1.e-12)

def regions(g,v):
    # Marker IDs refer to sewn material, never to a per-frame spatial subset.
    q,info=item(patterns,'W21')
    for k in ('f','labels','face_uv','uv'):
        np.testing.assert_array_equal(g[k],q[k])
    contour=info['contours']
    def ids(k):
        return g['labels'][contour[k]]
    left=v['loaded'][:,0]>0
    strap=g['support_distance_mm']<=25.
    mixed=g['f'][np.ptp(v['pin'][g['f']].astype(int),axis=1)>0]
    edge=np.unique(mixed)
    edge=edge[v['pin'][edge]]
    zones=dict(left=np.where(strap&left)[0],right=np.where(strap&~left)[0],
        armhole=np.unique(np.r_[ids('front.armhole_L'),ids('back.armhole_L')]),
        edge=edge[left[edge]],front=ids('front.hem'),back=ids('back.hem'))
    assert all(len(ix) for ix in zones.values())
    return zones

@lru_cache(maxsize=2)
def resource(cache,uid):
    p=Package(cache)
    b,layers,_=p.open(uid)
    g,v=layers[-1]
    m=Equipped(p,uid,'W21')
    x,y=reconstruct(p,uid)
    y=np.vstack(y[::-1])
    n=len(m.guide)
    zones=regions(g,v)
    # Match shirt_check on the exact support used for the original comparison.
    f=g['f']
    edges,count=np.unique(np.sort(np.vstack([f[:,[j,j-1]] for j in range(3)]),axis=1),axis=0,return_counts=True)
    border=np.unique(edges[count==1])
    hem=border[g['height_mm'][border]>.7*g['height_mm'].max()]
    s=Surface(SimpleNamespace(code='W21',m=m,g=g,zones=dict(front=hem,back=hem)))
    ht=cKDTree(y[:n]).query(x,distance_upper_bound=40.)[0]<40.
    return p,b,layers,g,v,m,x,y,zones,s,ht

def check(args):
    cache,out,name,uid,key,count,lo,hi=args
    p,b,layers,g,v,m,x0,y0,zones,s,ht=resource(cache,uid)
    mode=out.name
    fixed,blend=mask(g,v,mode)
    pull=Pull(p,uid,key,mode)
    n=len(fixed)
    total=len(y0)
    top=total>n
    dst=out/name
    main=out/'main'
    support=(out/'room'/uid/'support.bin').read_bytes()
    pin=np.frombuffer(support,'u1',total,16).astype(bool)
    w=np.frombuffer(support,'f',total,16+total).astype(float)[:,None]
    assert np.array_equal(pin[:n],fixed) and np.all(pin[n:])
    assert np.array_equal(w[:n,0],blend) and not np.any(w[n:])
    def data(k):
        return np.load(dst/(k+'.npy'),mmap_mode='r')
    skin,guide,mixed,shown=map(data,['skin','guide','mixed','shown'])
    def mmap(ext):
        return np.memmap(main/(name+ext),'f','r',shape=shown.shape)
    raw=mmap('.solver')
    sl=slice(lo,hi)
    np.testing.assert_array_equal(shown[sl],mmap('.bin')[sl])
    np.testing.assert_array_equal(raw[sl][:,pin],guide[sl][:,pin])
    assert peak(guide[0]*1000.-y0)<.001 and peak(skin[0]*1000.-x0)<.001
    poses=np.load(out/(key+'.npy'),mmap_mode='r')
    src=np.memmap(dst/'source.bin','f','r',shape=(count,1248+3*len(x0)+6*len(b['gravity_ids'])))
    np.testing.assert_array_equal(poses[sl],src[sl,:1248].reshape(-1,104,3,4))
    if pull.static:
        assert np.array_equal(skin[sl],np.broadcast_to(skin[0],skin[sl].shape))
        u=np.clip(np.minimum((np.arange(lo,hi)-66)/30,(156-np.arange(lo,hi))/30),0,1)
        target=np.broadcast_to(guide[0],guide[sl].shape).astype(float)*1000.
        target[:,:n,2]+=u[:,None]*pull.lift
        assert length(target-1000.*guide[sl].astype(float)).max()<.001
    delta=(raw[sl].astype(float)-guide[sl])*1000.
    pred=guide[sl].astype(float)*1000.+delta*(w+w*(1-w)*smooth((length(delta)[:,:,None]-4.)/14.))
    error=length(pred-1000.*mixed[sl].astype(float)).max()
    assert error<.001,error
    stages=dict(guide=guide[sl],solver=raw[sl],mix=mixed[sl],display=shown[sl])
    local=mixed[sl].copy()
    for j,i in enumerate(range(lo,hi)):
        bound=np.vstack([skin[i,ht],guide[i,n:]]).astype(float)*1000
        y=mixed[i,:n].astype(float)*1000
        local[j,:n]=cheap(s,guide[i,:n].astype(float)*1000,y,poses[i,:,:,:3],np.zeros_like(y),bound)*.001
    stages['local']=local
    empty=np.empty((0,3),'i')
    hits=contacts(out.parent/'measure.so',b['faces'],g['f'],empty,layers[0][0]['f'] if top else empty,
                  n,0,skin[sl],list(stages.values()))
    rows=[]
    f=g['f']
    held=fixed[f].all(1)
    free=~fixed[f].any(1)
    base=v['pin'][f].all(1)
    strap=(g['support_distance_mm'][f]<=25).all(1)
    for j,i in enumerate(range(lo,hi)):
        t=poses[i,:,:,:3].astype(float)
        rot=(m.cloth@t.reshape(104,9)).reshape(n,3,3)
        up=unit(rot[:,:,2])
        bind=m.bind@(skin[i].astype(float)*1000.)
        # Reference follows the actual moving skin with the standing garment offset.
        ref=bind+np.einsum('nij,nj->ni',rot,m.offset_mm)
        top_ratio=(strain(layers[0][0],guide[i,n:].astype(float)*1000.)/layers[0][0]['hard_ratio']).max() if top else 0.
        for k,(stage,q) in enumerate(stages.items()):
            y=q[j,:n].astype(float)*1000.
            ratios=strain(g,y)/g['hard_ratio']
            worst=ratios.max(1)
            idx=int(np.argmax(worst))
            shift=length(y-guide[i,:n].astype(float)*1000.)
            relative=((y-ref)*up).sum(1)
            fields={}
            for zone,ix in zones.items():
                fields[zone]=(y[ix,2]-y0[ix,2]).mean()
                fields[zone+'_slip']=relative[ix].mean()
            rows.append(dict(tick=i,stage=stage,limit=worst.max(),inner=top_ratio,
                held=worst[held].max(),strap=worst[strap].max(),base=worst[base].max(),
                boundary=worst[~(held|free)].max(),free=worst[free].max(),bad=(worst>1.).sum(),
                bad_held=(worst[held]>1.).sum(),face=idx,direction=ratios[idx].argmax(),
                height=g['height_mm'][f[idx]].mean(),pinned_mm=shift[fixed].max(),mix_error=error,
                **fields,**dict(zip(KEYS,hits[j,k]))))
    return rows

def verify(cache,out,names):
    jobs=[]
    for line in (out/'main/plan.txt').read_text().splitlines():
        name,uid,key,_,_,_,count,*_=line.split()
        if names and name not in names:
            continue
        count=int(count)
        trace=read(out/'main'/(name+'.csv'))
        assert len(trace)==count
        for i,r in enumerate(trace):
            assert int(r['step'])==i and int(r['restart'])==int(i==0)
            assert float(r['pin_mm'])==float(r['proxy_mm'])==0.
            assert int(r['it'])==int(r['sub'])==(4 if i else 0)
            assert int(r['dynamic'])==(2984 if out.name!='narrow' else 4355)
        jobs.extend((cache,out,name,uid,key,count,i,min(i+16,count)) for i in range(0,count,16))
    assert jobs
    rows=[]
    with ProcessPoolExecutor(max_workers=8) as pool:
        for job,chunk in zip(jobs,pool.map(check,jobs)):
            rows.extend(chunk)
            if job[-1]==job[5]:
                save(out/job[2]/'measure.csv',rows)
                print('verified',out.name,job[2],len(rows),flush=True)
                rows=[]

if __name__=='__main__':
    verify(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
