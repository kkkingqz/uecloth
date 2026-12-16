"""Read recorded states before and after positional guidance. All distances in mm."""
from pathlib import Path
import ctypes as ct
import csv,json,sys,time,multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'GarmentRelease'))
from analyze import load,metrics,unit,norm,trace,skin

def measure(g,x,z,lib):
    n=len(x[0])
    data=np.ascontiguousarray(np.column_stack([x.reshape(len(x),-1),z]),'f')
    uv=g['uv'][g['panels']]
    area=.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
    output=np.empty((len(x),9))
    func=ct.CDLL(str(lib)).observe
    func.argtypes=[ct.c_int]*6+[ct.c_void_p]*7
    func.restype=None
    arrays=[data,g['tri'],g['faces'],np.ascontiguousarray(g['body'],float),np.ascontiguousarray(g['normal'],float),area,output]
    assert all(a.flags.c_contiguous for a in arrays)
    func(n,len(g['body']),len(g['tri']),len(g['faces']),len(x),data.shape[1],*[a.ctypes.data for a in arrays])
    return output

def first(x):
    return int(np.argmax(x)) if x.any() else -1

def one(args):
    d,key,m,name,test,row=args
    out=d/'observed'
    if (out/(name+'.json')).exists():return name
    start=time.monotonic()
    while not (d/(name+'.csv')).exists() or (d/(name+'.csv')).stat().st_size<10000:
        if time.monotonic()-start>1200 or 'TRP_RELEASE_FAILED' in (d/'console.log').read_text():raise RuntimeError(name)
        time.sleep(2)
    timings=np.genfromtxt(d/(name+'.csv'),delimiter=',',names=True)
    assert len(timings)==331 and timings['max_skin_error_cm'].max()<.0001
    assert (timings['substeps'][1:]==(8 if test.endswith('8') or test=='eight' else 4 if test in ('steps','four') else 2)).all()
    g=load(d,key,row)
    x,z=trace(d,key,m,name)
    assert len(x)==331 and np.isfinite(x).all() and np.isfinite(z).all()
    assert np.array_equal(x[0],np.load(row['position_file'])['welded_m']*100)
    pre=np.fromfile(d/(name+'.before'),'f').reshape(31,x.shape[1],3)
    assert np.array_equal(pre[[0,30]],x[[0,30]])
    if test=='free':assert np.array_equal(pre,x[:31])
    if test=='wrist8':
        weights=np.fromfile(d/(key+'.weights'),'f')
        guide=np.fromfile(d/(key+'.guide'),'f').reshape(-1,3)
        cuff=weights==1
        assert np.array_equal(np.flatnonzero(cuff),np.sort(np.r_[g['left'],g['right']]))
        assert np.allclose(x[15:30,cuff],x[0,cuff]+guide[cuff],atol=.0001,rtol=0)
    lib=d/'contacts.so'
    mat=measure(g,x,z,lib)
    before=measure(g,pre,z[:31],lib)
    assert not mat[0,:6].any()
    assert np.array_equal(mat[30,:6],before[-1,:6])
    j=g['joints']
    offsets=[]
    for side,k in [('L','left'),('R','right')]:
        p=j['wrist.'+side]
        offsets.append(((x[:,g[k]].mean(1)-p)@unit(p-j['lowerarm01.'+side]))*10)
    cuff=np.mean(offsets,axis=0)
    hem=g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())]
    drop=(x[0,hem,2].mean()-x[:,hem,2].mean(axis=1))*10
    active=g['faces'][(g['caps'][0][g['faces']]>0).any(1)]
    def volume(v):
        a,b,c=v[active].astype(float).transpose(1,0,2)
        return (a*np.cross(b,c)).sum()/6
    loss=volume(g['body'])-volume(skin(g,z[-1]))
    first_after=first(mat[:,0]>0)
    first_before=first(before[:,0]>0)
    speed=norm(np.diff(x[-61:],axis=0))*600
    timer=timings['skin_ms'][31:]+timings['chaos_ms'][31:]
    result=dict(case=row['case'],start=row['mode'],test=test,rep=int(name[-1]),
                raw_hit=first_before,hit=first_after,created=int(0<=first_after<=30 and not before[first_after,0]),
                raw_peak=max(before[:,2]),post_peak=max(mat[:31,2]),
                through_frames=int(np.sum(mat[:,0]>0)),area=mat[-1,1],body=mat[-1,0],pierce=mat[-1,2],
                worst=max(mat[:,2]),fold=mat[-1,3],skin_new=mat[-1,4],flips=mat[-1,5],
                skin_frames=int(sum(mat[:,4]>0)),flip_frames=int(sum(mat[:,5]>0)),
                depth=10*z[-1].max(initial=0),volume_ml=loss,cuff30=cuff[30],cuff=cuff[-1],
                drop=drop[-1],speed95=np.percentile(speed,95),prep=timings['prep_ms'][0]+timings['init_ms'][0],
                ms50=np.median(timer),ms95=np.percentile(timer,95),ms99=np.percentile(timer,99),**metrics(g,x[-1]))
    np.savez(out/(name+'.npz'),frames=mat,before=before,drop=drop,cuff=offsets)
    (out/(name+'.json')).write_text(json.dumps(result,default=float))
    return name,round(result['pierce'],2),round(loss,1)

if __name__=='__main__':
    d=Path(sys.argv[1])
    sel={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    cases=[l.split('|') for l in (d/'cases.txt').read_text().splitlines()]
    (d/'observed').mkdir(exist_ok=True)
    with ProcessPoolExecutor(int(sys.argv[2]),mp_context=mp.get_context('fork')) as pool:
        for r in pool.map(one,[(d,*args,sel[args[0]]) for args in cases]):print(r,flush=True)
