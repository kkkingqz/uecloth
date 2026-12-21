"""Replay recorded post-solver inputs. Arrays in metres except inside Display."""
from types import SimpleNamespace
from pipeline import model,Path,sys,np,wp,Display,view,save
from package_io import Package
from refine import DisplayFit
from geometry import smooth
from inspect_outfit import contacts,KEYS,norm

def archived(root,ax,top,b,g):
    uid='W44_B_'+('top' if top else 'base')
    path,=root.glob('*_reenter/session/*/*/main/'+uid+'.solver')
    main=path.parent
    d=main.parent
    model.cache_clear()
    s=model(ax,'W44_B')
    n=len(g['mass'])
    nb=len(s.m.rest)
    assert np.array_equal(s.m.geo.f,b['faces']) and np.array_equal(s.m.geo.t,g['f'])
    data=(d/'room'/uid/'support.bin').read_bytes()
    _,total,ni,nf=np.frombuffer(data,'i',4)
    weight=np.frombuffer(data,'f',total,16+total)
    ids=np.frombuffer(data,'i',ni,16+5*total)
    faces=np.frombuffer(data,'i',nf,16+5*total+4*ni).reshape(-1,3)
    guide=view(d/'room',uid,'move',total,nb)[:132]
    x,y=guide[:,:nb],guide[:,nb:]
    env=x
    if top:
        shell=np.stack([np.load(d.parent/'cover/W44_B'/f'{i}.npy')[:nb]*.001 for i in range(96)])
        env=shell[np.maximum(0,np.arange(132)-36)]
    with np.load(main/'directions.npz') as f:
        s.tr.g['work_ratio']=s.m.g['work_ratio']=f['work']
        s.m.envelope=np.where(np.isfinite(f['limit']),f['limit'],g['hard_ratio'])
    dev=Display(s,env[0]*1000.)
    def read(ext):
        return np.memmap(main/(uid+ext),'f','r',shape=y.shape)
    return SimpleNamespace(dev=dev,skin=x,bound=env,guide=y,raw=read('.solver'),
        mixed=np.load(main/(uid+'.npy')),shown=read('.bin'),weight=weight,ids=ids,faces=faces,
        blind=np.load(main/(uid+'_blind.npy')) if top else None)

def replay(out,case,d,g,b,t,sl,levels):
    n=len(g['mass'])
    dev=d.dev
    target=out/case
    target.mkdir(exist_ok=True)
    ii=np.arange(len(d.raw))[sl]
    x=d.skin[sl]
    stages={key:q[sl].copy() for key,q in [('guide',d.guide),('solver',d.raw),('mix',d.mixed),('display',d.shown)]}
    w=d.weight.astype(float)[:,None]
    delta=stages['solver'].astype(float)-stages['guide']
    err=norm((w+w*(1-w)*smooth((norm(delta)[:,:,None]*1000-4)/14))*delta+stages['guide']-stages['mix']).max()*1000
    assert err<.001,err
    trace=[] if d.ids is None else ['fair','bridge','limits','waist','detail']
    dev.trace={k:wp.empty_like(dev.p) for k in trace}
    def sample(i,mode):
        return tuple(np.asarray(a*1000.,'f') for a in (
            d.skin[i] if mode=='blind' else d.bound[i],
            (d.mixed if mode=='no_anchor' else d.guide)[i,:n],
            (d.raw if mode=='no_mix' else d.guide if mode=='guided' else d.mixed)[i,:n]))
    dev.prepare(sample(0,''),32,36,True,-1.,2)
    weight=dev.front.numpy().copy()
    rate=dev.rate.numpy().copy()
    for mode,factor in levels.items():
        dev.rate.assign(rate*(int(mode[4:].split("_")[0])/100 if mode.startswith('rate') else 1.))
        dev.front.assign(weight*factor)
        for key in ([mode]+trace if mode=='replay' else [mode]):
            stages[key]=stages['mix'].copy()
        for j,i in enumerate(ii):
            z,ms,_=dev.compute(sample(i,mode))
            stages[mode][j,:n]=z*.001
            if mode=='replay':
                for k,val in dev.trace.items():
                    stages[k][j,:n]=val.numpy()*.001
    if d.ids is not None:
        # Counterfactual only at display time. Keep the solved step and all other settings.
        from copy import copy
        surf=copy(dev.s)
        surf.m=copy(dev.s.m)
        surf.m.geo=copy(surf.m.geo)
        surf.m.geo.f=d.faces
        reduced=Display(surf,d.bound[0,d.ids]*1000.)
        def proxy_sample(i):
            x,g,y=sample(i,'')
            return x[d.ids],g,y
        reduced.prepare(proxy_sample(0),32,36,True,-1.,2)
        stages['reduced']=stages['mix'].copy()
        for j,i in enumerate(ii):
            stages['reduced'][j,:n]=reduced.compute(proxy_sample(i))[0]*.001
    diff=norm(stages.pop('replay')-stages['display']).max()*1000
    print(case,'max errors mm',err,diff,flush=True)
    if d.ids is not None:
        assert diff==0,diff
    if 'blind' in stages:
        assert norm(stages['blind'][:,:n]-d.blind[sl]).max()*1000<.01
    np.savez(target/'stages.npz',ticks=ii,limit=dev.s.m.envelope,**stages)
    empty=np.empty((0,3),'i')
    def test(f,skin,items):
        return contacts(out/'measure.so',f,g['f'],empty,t['f'] if d.raw.shape[1]>n else empty,n,0,skin,items)
    from concurrent.futures import ThreadPoolExecutor
    def block(lo):
        sl=slice(lo,lo+10)
        return test(b['faces'],x[sl],[v[sl] for v in stages.values()])
    with ThreadPoolExecutor(6) as pool:
        hits=np.concatenate(list(pool.map(block,range(0,len(x),10))))
    rows=[]
    for k,key in enumerate(stages):
        for i,tick in enumerate(ii):
            rows.append(dict(stage=key,tick=tick,**dict(zip(KEYS,hits[i,k]))))
        q=stages[key][:,:n]*1000.
        print(case,key,np.round(norm(q-stages['solver'][:,:n]*1000).max(),2),
              np.count_nonzero(hits[:,k,[0,3,5]],axis=0),flush=True)
    save(target/'pairs.csv',rows)
    if d.ids is not None:
        proxy=test(d.faces,d.bound[sl][:,d.ids],list(stages.values()))
        save(target/'proxy.csv',[dict(stage=key,tick=tick,proxy_pairs=proxy[i,k,0],
            shell_mm=1000*norm(d.bound[tick,d.ids]-d.skin[tick,d.ids]).max())
            for k,key in enumerate(stages) for i,tick in enumerate(ii)])

if __name__=='__main__':
    out,cache,root,ax=map(Path,sys.argv[1:5])
    wp.set_device('cuda:0')
    b,((t,_),(g,v)),_=Package(cache).open('W09_W44')
    for top in [False,True]:
        d=archived(root,ax,top,b,g)
        levels=dict(replay=1.,no_mix=1.,no_anchor=1.,guided=1.,off=0.,quarter=.25,half=.5,three=.75)
        levels.update(dict(rate10=0.,rate20=0.,rate35=0.,rate50=0.,rate75=0.,rate50_25=.25))
        if top:
            levels['blind']=1.
        replay(out,'record_'+('top' if top else 'base'),d,g,b,t,slice(71,86),levels)
