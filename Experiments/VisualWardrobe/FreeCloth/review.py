import csv
import ctypes as ct
import sys
from pathlib import Path
import numpy as np
from assets import Input


def save(file,rows):
    with file.open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k:round(float(v),6) if isinstance(v,(float,np.floating)) else v for k,v in r.items()})


def dist(a,b):
    return np.linalg.norm(a-b,axis=-1)*1000


def rms(x):
    return np.sqrt((x*x).mean(axis=-1))


def take(folder,id,n):
    trace=np.genfromtxt(folder/(id+'.csv'),names=True,delimiter=',',dtype=None,encoding='utf-8')
    x=np.memmap(folder/(id+'.bin'),'<f4','r',shape=(len(trace),n,3))
    assert x.nbytes==(folder/(id+'.bin')).stat().st_size and np.isfinite(x).all()
    return trace,x


def measures(a,folder,id,key,n):
    t,x=take(folder,id,a.n)
    assert len(t)==n and np.array_equal(t['step'],np.arange(n))
    orig=a.clips[key][:n,a.nb:]
    active=~a.pin
    np.testing.assert_array_equal(x[:,a.pin],orig[:,a.pin])
    edges=np.unique(np.sort(np.concatenate([a.f[:,[0,1]],a.f[:,[1,2]],a.f[:,[2,0]]]),axis=1),axis=0)
    border=edges[a.pin[edges[:,0]]!=a.pin[edges[:,1]]]
    def lengths(y,e):
        return dist(y[:,e[:,0]],y[:,e[:,1]])
    gap=abs(lengths(x,border)-lengths(orig,border))
    diff=dist(x[:,active],orig[:,active])
    step=dist(x[1:,active],x[:-1,active])
    row=dict(batch=folder.name,id=id,clip=key,frames=n,gpu_valid=int((t['gpu_ms']>0).sum()),
             dynamic=t['dynamic'][0],points=t['particles'][0],proxy=t['proxy'][0],sub=t['sub'].max(),
             iterations=t['it'].max(),ispc=t['ispc'][0],rss_mib=max(t['rss_mib']),buffer_mib=max(t['cache_mib']),
             first_ms=t['interval_ms'][0],frame_peak_ms=max(t['interval_ms'][1:]),
             over_16_67=int((t['interval_ms'][1:]>1000/60).sum()),
             pin_mm=t['pin_mm'].max(),proxy_mm=t['proxy_mm'].max(),
             boundary_p95_mm=np.percentile(gap,95),boundary_max_mm=gap.max(),
             free_rms_mm=rms(diff).max(),free_step_mm=step.max())
    for name,col in [('frame','interval_ms'),('draw','draw_ms'),('chaos','chaos_ms'),('gpu','gpu_ms')]:
        row[name+'_p50_ms'],row[name+'_p95_ms']=np.percentile(t[col][1:],[50,95])
    return row


def geometry(a,folder,id,key,n,lib,indices=None):
    t,x=take(folder,id,a.n)
    if indices is not None:
        ix=indices
    elif folder.name in ('cost','refine'):
        ix={'stand':[5,15,30,45,60],'rapid_squats':[12,16,18,24,36,54,57,75,93,100,112,128,140],
            'reversals':[12,24,30,37,50,64,78,92,110,132,151,174]}[key]
    elif folder.name=='screen':
        ix=[12,16,18,25,38,39,45,54]
    else:
        ix=[14,20,32,42,53] if any(i in id for i in ('original','thickness','friction','duplicate')) else []
    fn=lib.compareSurfaces
    ptr=ct.c_void_p
    fn.argtypes=[ct.c_int,ptr,ct.c_int,ptr,ptr,ptr,ptr,ptr,ptr]
    fn.restype=None
    tc=np.ascontiguousarray(a.f,'i')
    tb=np.ascontiguousarray(a.body_faces,'i')
    active=~a.pin
    for i in ix:
        body=np.ascontiguousarray(a.clips[key][i,:a.nb],float)
        cloth=np.ascontiguousarray(x[i],float)
        count=np.zeros(4,'i')
        gaps=np.zeros(a.n)
        fn(len(tc),tc.ctypes.data,len(tb),tb.ctypes.data,active.ctypes.data,body.ctypes.data,
           cloth.ctypes.data,count.ctypes.data,gaps.ctypes.data)
        yield dict(batch=folder.name,id=id,step=i,body_pairs=count[0],self_pairs=count[1],
                   free_body_pairs=count[2],free_self_pairs=count[3],
                   gap_p10_mm=np.percentile(gaps[active],10),gap_p50_mm=np.median(gaps[active]))


def compare(room,out,name):
    folder=out/name
    lib=ct.CDLL(str(out/'contact.so'))
    meshes={k:Input(room,k) for k in ['W30','W44']}
    result=[]
    hits=[]
    for line in (folder/'plan.txt').read_text().splitlines():
        id,k,key,level,collider,option,n,*_=line.split()
        a=meshes[k]
        result.append(measures(a,folder,id,key,int(n)))
        hits.extend(geometry(a,folder,id,key,int(n),lib))
        print(id,len(hits),flush=True)
    save(out/'metrics'/(name+'.csv'),result)
    if hits:
        save(out/'metrics'/(name+'_contact.csv'),hits)


if __name__=='__main__':
    compare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
