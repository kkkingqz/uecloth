"""Measured intervals only. A restored trial starts at the checkpoint, frame 300."""
from geo import *
import re,importlib.util
spec=importlib.util.spec_from_file_location('released',Path('Experiments/GarmentRelease/analyze.py'))
sys.path.append('Experiments/GarmentRelease')
release=importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
phases={'common':(300,1260),'slow':(300,480),'fast':(540,576),'lean':(636,792),
        'turn':(816,924),'leg':(954,1056),'shift':(1104,1140),'end':(1200,1260)}
samples=[0,240,300,301,306,330,390,480,558,576,714,792,840,858,924,990,1104,1116,1140,1260]
def rms(v):return np.sqrt(np.mean(np.sum(v.astype(float)**2,axis=-1)))*10
def diff(x,y):return norm(x.astype(float)-y)*10
def percent(v):return np.percentile(v,[50,95,99])
def item(args):
    d,r,main=args
    label,key=r['label'],r['key']
    case=r['base']
    dest=d/'observed'/(label+'.npy')
    for _ in range(480):
        if dest.exists():break
        time.sleep(4)
    log=(d/'console.log').read_text()
    times=np.genfromtxt(d/(label+'.csv'),delimiter=',',names=True)
    raw,x,z,p,q,y=read7(d,r)
    first=int(times[0]['frame'])
    assert np.array_equal(times['frame'],np.arange(first,1261))
    assert np.all(times['substeps'][1:]==(2 if r['action']=='twostep' else 4))
    assert times['max_skin_error_cm'].max()<.0001
    geo=np.load(dest)
    assert geo.shape==(len(x),22)
    g=dict(np.load(info(d)[key]['fixed_file']))
    s=load7(d,r)
    marks=s['marks']
    w=s['mask'][np.searchsorted(s['active'],marks)].astype(float)
    dyn=norm(w@q)*10
    labels=list(s['labels'])
    def head(name):
        j=labels.index(name)
        return s['matrices'][first:,j]@np.r_[s['heads'][j],1]
    wrist=head('wrist.L')
    axis=wrist-head('lowerarm01.L')
    cuff=((x[:,g['left']].mean(1)-wrist)*axis).sum(1)/norm(axis)*10
    hem=np.unique(g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())])
    level=(x[:,hem,2].mean(1)-head('root')[:,2])*10
    i=300-first
    fields=dict(label=label,key=key,rep=int(r['rep']))
    t=times[i+1:]
    total=t['skin_ms']+t['chaos_ms']
    perf=re.search(r'TRP_REST_SETUP '+label+r' read_ms=([0-9.]+) rss_mib=([0-9.]+)',log)
    if not perf:assert r['action']=='moving'
    read,rss=perf.groups() if perf else ('0','')
    save=re.search(r'TRP_REST_WRITE '+label+r' ([0-9.]+)',log)
    s0=geo[i:]
    run=dict(**fields,origin=r['source'] or ('fresh' if 'savefit' in (d/'cases.txt').read_text() and (r['rep']=='1' or key.startswith('ease')) else 'input'),
        first=first,frames=len(raw),prep_ms=times['prep_ms'][0],init_ms=times['init_ms'][0],
        read_ms=float(read),save_ms=float(save[1]) if save else '',rss_mib=float(rss) if rss else '',
        steps=int(times['substeps'][-1]),skin_ms=np.median(t['skin_ms']),chaos_ms=np.median(t['chaos_ms']),
        p50_ms=percent(total)[0],p95_ms=percent(total)[1],p99_ms=percent(total)[2],
        peak_mm=s0[:,2].max(),worst=int(s0[:,2].argmax()+300),
        hem_end_mm=level[-1]-level[i],cuff_end_mm=cuff[-1]-cuff[i],
        speed95=np.percentile(norm(np.diff(x[-61:],axis=0))*600,95),
        chest_dynamic_mm=dyn[1104-first:,0].max(),arm_dynamic_mm=dyn[1104-first:,3].max(),
        chest_load=p[1104-first:1141-first,:2].mean(),arm_load=p[1104-first:1141-first,3].mean(),
        gap_rest=geo[i,20:].min(),gap_min=s0[:,20:].min(),gap_median=np.median(s0[:,20:].min(axis=1)),
        positive_gap_frames=(s0[:,20:].min(axis=1)>0).sum(),error_mm=times['max_skin_error_cm'].max()*10)
    parts=[];material=[];match=[];pairs=[]
    for a,b in [(390,558),(300,480),(300,576),(300,792),(300,924),(300,1104)]:
        j,h=a-first,b-first
        assert np.array_equal(s['pose'][a],s['pose'][b])
        pairs.append(dict(**fields,frame1=a,frame2=b,cloth_rms_mm=rms(x[j]-x[h]),
            cloth_max_mm=diff(x[j],x[h]).max(),depth_max_mm=abs(z[j]-z[h]).max()*10,
            skin_rms_mm=rms(y[j]-y[h]),hem_change_mm=level[h]-level[j],cuff_change_mm=cuff[h]-cuff[j]))
    for ph,(a,b) in phases.items():
        sel=slice(a-first,b-first+1)
        v=geo[sel]
        hit=v[:,0]>0
        delta=np.diff(np.r_[0,hit.astype(int),0])
        streak=np.flatnonzero(delta==-1)-np.flatnonzero(delta==1)
        parts.append(dict(**fields,phase=ph,frames=len(v),body_frames=hit.sum(),first_hit=a+hit.argmax() if hit.any() else -1,
            longest=streak.max(initial=0),pairs_max=int(v[:,0].max()),area_max_cm2=v[:,1].max(),peak_mm=v[:,2].max(),
            self_frames=(v[:,3]>0).sum(),skin_frames=(v[:,4]>0).sum(),flip_frames=(v[:,5]>0).sum(),
            elbow_frames=(v[:,15]>0).sum(),elbow_max=v[:,15].max(),wrist_frames=(v[:,16]>0).sum(),
            torso_frames=(v[:,18]>0).sum(),chest_gap_min=v[:,20:].min(),depth_mm=z[sel].max()*10,
            load=p[sel,:2].mean(),hem_change_mm=level[sel][-1]-level[i],cuff_change_mm=cuff[sel][-1]-cuff[i]))
    if first:
        previous=dict(key=r['base'],label=r['source'],source='')
        old,ox,oz,op,oq,oy=read7(main,previous)
        assert np.array_equal(old[300],raw[0])
    for f in sorted(set(samples+[run['worst']])):
        if f<first:continue
        j=f-first
        v=geo[j]
        material.append(dict(**fields,frame=f,body=int(v[0]),self_pairs=int(v[3]),added=int(v[4]),flips=int(v[5]),
            depth_mm=v[2],indent_mm=10*z[j].max(),elbow_pairs=int(v[15]),gap_mm=v[20:].min(),**release.metrics(g,x[j])))
        if first:
            match.append(dict(**fields,frame=f,source=r['source'],cloth_rms_mm=rms(x[j]-ox[f]),
                cloth_max_mm=diff(x[j],ox[f]).max(),skin_max_mm=diff(y[j],oy[f]).max(),
                depth_max_mm=10*abs(z[j]-oz[f]).max(),load_diff=abs(p[j]-op[f]).max()))
    print(label,'peak',run['peak_mm'],'gap',run['gap_median'],flush=True)
    return [run],parts,material,match,pairs

if __name__=='__main__':
    d,out,src=map(Path,sys.argv[1:4])
    out.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(int(sys.argv[4]),mp_context=mp.get_context('fork')) as pool:
        results=list(pool.map(item,[(d,r,src) for r in jobs7(d)]))
    for name,group in zip(['runs','phases','material','checkpoint','same_pose'],zip(*results)):
        records=[r for rows in group for r in rows]
        if records:table(out/(name+'.csv'),records)
