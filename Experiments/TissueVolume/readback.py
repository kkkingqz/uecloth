"""Offline checks for prescribed and coupled volume runs. cm in UE, mm in tables."""
import csv,json,hashlib,sys,time,multiprocessing as mp
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'ReleaseContact'))
from observe import load,measure,metrics,skin,norm,unit,trace

def inputs(d):
    rows={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    for line in (d/'cases.txt').read_text().splitlines():
        key,m,name,test=line.split('|')
        yield d,key,int(m),name,test,rows[key]

def states(d,key,m,name,test,r):
    g=load(d,key,r)
    band=test.startswith('band')
    n=len(g['body'])
    response=np.fromfile(d/(name+'.response'),'f').reshape(-1,n)
    if band:
        x=None
        z=np.vstack((np.zeros_like(response[:1]),response))
    else:
        x,raw=trace(d,key,m,name)
        assert len(x)==331 and np.all(np.isfinite(x)) and not raw[0].any()
        assert np.array_equal(x[0],np.load(r['position_file'])['welded_m']*100)
        z=np.vstack((raw,response))
    assert len(z)==451 and np.all(np.isfinite(z))
    cap=g['caps'][int(m==3)]
    assert np.all(z>=-.32*cap-1e-6) and np.all(z<=cap+1e-6)
    if test.endswith('1'):assert z.min()==0
    assert np.max(abs(z[331:]-z[330:-1]*np.float32(.84)))<1e-6
    return g,x,z

def volume(g,z):
    # Signed change, with outward motion isolated by recomputing the same mesh inward only.
    f=g['faces']
    t=f[(z[f]!=0).any(1)]
    def vol(v):
        a,b,c=v[t].astype(float).transpose(1,0,2)
        return (a*np.cross(b,c)).sum()/6
    ref=vol(g['body'])
    lost=ref-vol(skin(g,z))
    inward=ref-vol(skin(g,z.clip(0)))
    return dict(loss_ml=lost,inward_ml=inward,outward_ml=inward-lost,
                returned_pct=100*(inward-lost)/inward if inward else 0.,
                depth_mm=10*z.max(initial=0),rise_mm=-10*z.min(initial=0))

def skin_only(g,z,lib):
    # One disjoint sentinel face lets the unchanged 8.3 observer check the skin alone.
    dummy=dict(g,tri=np.array([[0,1,2]],'i'),panels=g['panels'][:1])
    x=np.tile(np.array([[[300,0,0],[301,0,0],[300,1,0]]],'f'),(len(z),1,1))
    mat=measure(dummy,x,z,lib)
    assert not mat[:,:4].any()
    return mat

def one(args):
    d,key,m,name,test,r=args
    out=d/'observed'
    path=out/(name+'.json')
    if path.exists():return name
    band=test.startswith('band')
    source=d/(name+('.response.csv' if band else '.csv'))
    start=time.monotonic()
    while not source.exists() or source.stat().st_size<9000:
        if time.monotonic()-start>1200:raise TimeoutError(name)
        time.sleep(2)
    g,x,z=states(*args)
    result=dict(case=r['case'],figure=r['id'],mode=m,test=int(test[-1]),rep=int(name[-1]),**volume(g,z[330]))
    times=np.genfromtxt(d/(name+'.response.csv'),delimiter=',',names=True)
    assert np.array_equal(times['frame'],np.arange(1 if band else 331,451))
    lib=d/'contacts.so'
    if band:
        sha=hashlib.sha256(z).hexdigest()
        result.update(sha=sha)
        first=out/(name[:-1]+'1.json')
        if name.endswith('1') or not first.exists() or json.loads(first.read_text())['sha']!=sha:
            mat=skin_only(g,z,lib)
        else:
            mat=np.load(out/(name[:-1]+'1.npz'))['mat']
        timer=times['skin_ms'][30:330]
        result.update(prep=times['prep_ms'][0])
    else:
        real=measure(g,x,z[:331],lib)
        assert not real[0,:6].any()
        mat=np.vstack([real,skin_only(g,z[331:],lib)])
        timings=np.genfromtxt(source,delimiter=',',names=True)
        assert np.array_equal(timings['frame'],np.arange(331)) and timings['max_skin_error_cm'].max()<.0001
        assert (timings['substeps'][1:]==8).all() and not timings['hold'][30:].any()
        timer=timings['skin_ms'][31:]
        hem=g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())]
        j=g['joints']
        cuffs=[]
        for side,k in [('L','left'),('R','right')]:
            p=j['wrist.'+side]
            cuffs.append(10*((x[-1,g[k]].mean(0)-p)@unit(p-j['lowerarm01.'+side])))
        result.update(prep=timings['prep_ms'][0]+timings['init_ms'][0],body=real[-1,0],area=real[-1,1],pierce=real[-1,2],
            worst=real[:,2].max(),max_area=real[:,1].max(),hit_frames=int(sum(real[:,0]>0)),free_hits=int(sum(real[31:,0]>0)),
            fold=real[-1,3],fold_frames=int(sum(real[:,3]>0)),cuff=np.mean(cuffs),drop=10*(x[0,hem,2].mean()-x[-1,hem,2].mean()),
            speed95=np.percentile(norm(np.diff(x[-61:],axis=0))*600,95),**metrics(g,x[-1]))
        for p in (50,95,99):result['step'+str(p)]=np.percentile(timer+timings['chaos_ms'][31:],p)
    for p in (50,95,99):result['skin'+str(p)]=np.percentile(timer,p)
    residual=abs(z[330:]).max(1)*10
    result.update(new=mat[330,4],flip=mat[330,5],new_frames=int(sum(mat[:331,4]>0)),flip_frames=int(sum(mat[:331,5]>0)),
            recovery_defect_frames=int(sum(mat[331:,4:6].any(1))),half_steps=int(np.argmax(residual<=.5*residual[0])),
            five_steps=int(np.argmax(residual<=.05*residual[0])),residual_mm=residual[-1],after_ml=volume(g,z[-1])['loss_ml'],
            skin_speed95=np.percentile(np.abs(np.diff(z[270:331],axis=0))*600,95))
    np.savez(out/(name+'.npz'),mat=mat)
    path.write_text(json.dumps(result,default=float))
    return name,round(result['loss_ml'],1),round(result['rise_mm'],2),int(result['new']),int(result['flip'])

if __name__=='__main__':
    d=Path(sys.argv[1])
    (d/'observed').mkdir(exist_ok=True)
    jobs=sorted(inputs(d),key=lambda a:a[3][-1]) if 'bands' in d.name else list(inputs(d))
    with ProcessPoolExecutor(int(sys.argv[2]),mp_context=mp.get_context('fork')) as pool:
        for r in pool.map(one,jobs):print(*r,flush=True)
