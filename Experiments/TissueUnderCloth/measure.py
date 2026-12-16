from records import *
import json
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp

zones=['chest.L','chest.R','abdomen','arm.L','arm.R','thigh.L','thigh.R']
def settle(x,peak):
    above=np.where(x>.05*peak)[0]
    return 0 if len(above)==0 else (-1 if above[-1]+1==len(x) else (above[-1]+1)*1000/60)

def analyze(arg):
    d,label=arg
    key,mode,rep=label.rsplit('_',2)
    band=mode!='moving'
    k=key[-1]
    s=baseline(d,k)
    meta=dict(label=label,figure=k,variant=mode if band else key[6:8],rep=int(rep))
    import time
    if not band:
        for _ in range(600):
            if (d/(label+".csv")).exists():break
            time.sleep(2)
    raw,x,z,p,q,y=buffers(d,label)
    m=s['marks']
    w=s['mask'][np.searchsorted(s['active'],m)].astype(float)
    free=s['tracks']['full_mm']
    dynamic=10*(w@q)
    total=10*(y[:,m].astype(float)-s['tracks']['world_cm'])
    # Independent integration using saved acceleration, gravity and measured local compression.
    cfg=json.loads((d/'settings.json').read_text())['parameters']
    omega,damp,gain,limit=np.array([cfg[n.split('.')[0]] for n in zones]).T[:,:,None]
    omega=2*np.pi*omega
    force=gain*(s['tracks']['gravity_cm_s2']-s['tracks']['accel_cm_s2'])
    assert np.all(norm(force/omega**2)<=limit.ravel())
    cap=np.fromfile(d/(key+'.skin'),'f',len(s['rest']),offset=16)[s['active']]
    ratio=np.maximum(z[:,s['active']],0)/np.where(cap>0,cap,np.inf)
    weights=s['mask'].astype(float)
    load=ratio@weights/weights.sum(0)
    assert abs(p-load).max()<1.e-5
    u=np.zeros((7,3));v=u.copy();check=0
    for i in range(1,1261):
        l=load[i,:,None]
        k1=omega**2*(1+2*l)
        c=2*damp*omega*(1+3*l)
        for _ in range(4):
            v+=(force[i]-k1*u-c*v)/240
            u+=v/240
        check=max(check,abs(q[i]-u).max()*10)
    assert check<.0001,(label,check)
    if mode=='openband':
        assert not p.any() and not z.any() and abs(total-free).max()<.001
        for i in range(0,1261,32):
            ref=s['pose'][i:i+32].copy()
            ref[:,s['active']]+=s['full'][i:i+32]
            assert np.array_equal(ref,y[i:i+32])
    data=[]
    for j,zone in enumerate(zones):
        a=norm(free[:,j]);b=norm(dynamic[:,j]);c=norm(total[:,j]-total[1104,j])
        peak=a[1104:].max();response=b[1104:].max()
        data.append(dict(**meta,zone=zone,rest_load=p[300,j],shift_load=p[1104:1141,j].mean(),
            shift_depth_mm=z[1104:1141,m[j]].mean()*10,free_mm=peak,dynamic_mm=response,
            reduction_pct=100*(1-response/peak),total_excursion_mm=c[1104:1141].max(),
            total_stop_mm=c[1140],dynamic_stop_mm=b[1140],free_settle_ms=settle(a[1140:],peak),
            settle_ms=settle(b[1140:],response),total_settle_ms=settle(c[1140:],c[1104:1141].max()),
            slow_mm=b[300:481].max(),fast_mm=b[540:577].max(),lean_mm=b[636:793].max(),
            turn_mm=b[816:925].max(),leg_mm=b[954:1057].max(),total_end_mm=c[-1],
            speed95_mm_s=np.percentile(norm(np.diff(total[-61:,j],axis=0))*60,95)))
    observed=d/'observed'/((label[:-1]+'1' if band else label)+'.npy')
    import time
    for _ in range(600):
        if observed.exists():break
        time.sleep(2)
    mat=np.load(observed)
    assert mat.shape==(1261,14)
    timing=np.genfromtxt(d/(label+('.response.csv' if band else '.csv')),delimiter=',',names=True)
    assert len(timing)==1261 and np.array_equal(timing['frame'],np.arange(1261))
    ext='.response' if band else '.bin'
    row=dict(**meta,sha256=sha(d/(label+ext)),error_mm=check,position_error_mm=mat[:,13].max(),
             prep_ms=timing['prep_ms'][0],skin_ms=np.median(timing['skin_ms'][301:]))
    times=timing['skin_ms'][301:]
    depth=abs(z).max(axis=1)*10
    if band:
        recover=depth[1139:1260]
    else:
        assert (timing['substeps'][1:]==4).all() and timing['max_skin_error_cm'].max()<.0001
        response=np.memmap(d/(label+'.response'),'f','r').reshape(120,-1)
        assert np.isfinite(response).all()
        recover=np.r_[depth[-1],10*abs(response[:,28:28+y.shape[1]]).max(axis=1)]
        assert np.max(abs(response[-1,-3*y.shape[1]:].reshape(-1,3)-s['pose'][-1]))<.0001
        times=times+timing['chaos_ms'][301:]
        row.update(init_ms=timing['init_ms'][0],chaos_ms=np.median(timing['chaos_ms'][301:]),
                   kinematic_error_mm=10*timing['max_skin_error_cm'].max(),
                   rest_speed95=np.percentile(norm(np.diff(x[-61:],axis=0))*600,95))
    assert np.allclose(recover,recover[0]*.84**np.arange(121),atol=1e-5)
    row.update(zip(['p50_ms','p95_ms','p99_ms'],np.percentile(times,[50,95,99])))
    row.update(depth_peak=depth.max(),before_release_mm=recover[0],after100_mm=recover[6],
               after300_mm=recover[18],after2s_mm=recover[-1],recovery_ms=settle(recover,recover[0]))
    parts=[]
    for phase,lo,hi in [('all',0,1261),('rest',240,301),('slow',300,481),('fast',540,577),
                         ('lean',636,793),('turn',816,925),('leg',954,1057),('shift',1104,1141),('end',1200,1261)]:
        r=mat[lo:hi]
        hit=r[:,0]>0
        changes=np.diff(np.r_[0,hit.astype(int),0])
        lengths=np.where(changes==-1)[0]-np.where(changes==1)[0]
        parts.append(dict(**meta,phase=phase,frames=len(r),hits=sum(hit),hit_max=int(r[:,0].max()),
            first_hit=lo+hit.argmax() if hit.any() else -1,longest=int(lengths.max(initial=0)),
            area_cm2=r[:,1].max(),pierce_mm=r[:,2].max(),worst_frame=lo+r[:,2].argmax(),
            cloth_self=sum(r[:,3]>0),skin_self=sum(r[:,4]>0),flips=sum(r[:,5]>0),
            skin_max=int(r[:,4].max()),flip_max=int(r[:,5].max()),indent_mm=10*z[lo:hi].max(),
            rise_mm=-10*z[lo:hi].min(),inward_ml=r[:,7].mean(),outward_ml=r[:,8].mean(),
            loss_ml=r[:,9].mean(),vs_free_ml=r[:,10].mean()))
    return row,parts,data

if __name__=='__main__':
    d,out=map(Path,sys.argv[1:])
    out.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(3,mp_context=mp.get_context('fork')) as pool:
        records=list(pool.map(analyze,[(d,label) for key,m,label,mode in jobs(d)]))
    runs,parts,data=zip(*records)
    for r in runs:
        if r['variant'] in ('openband','sliding'):
            assert len({t['sha256'] for t in runs if t['variant']==r['variant'] and t['figure']==r['figure']})==1
    table(out/'runs.csv',runs)
    table(out/'phases.csv',[r for a in parts for r in a])
    table(out/'zones.csv',[r for a in data for r in a])
    print(len(runs),max(r['error_mm'] for r in runs),max(r['position_error_mm'] for r in runs))
