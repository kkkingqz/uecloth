"""Measure Chaos motion relative to the moving guide and an age-matched still run."""
from axial_markers import Track, SAMPLES, KEYS, np, Path, sys, dot, save, strain, ProcessPoolExecutor
from axial_room import SETTLE, LENGTHS
from review import take



def plan(out,group):
    return [line.split() for line in (out/group/'plan.txt').read_text().splitlines()]


def measure(job):
    out,group,config=job
    case,uid,clip=config[:3]
    steps=int(config[6])
    code,b,profile,key=case.split('_')
    still=key in ('rest','repeat','pull')
    c=KEYS[code][0] if still else key
    m=Track(out,code,b,c)
    n=len(m.y[0])
    folder=out/group
    t,x=take(folder,case,n)
    assert len(x)==steps and (t['step']==np.arange(steps)).all()
    assert np.all(t['dynamic']==(~m.pin).sum()) and (t['restart'].sum()==1)
    assert (t['sub'][1:]==4).all() and (t['it'][1:]==4).all()
    assert t['pin_mm'].max()==0 and t['proxy_mm'].max()==0
    # Cross-check actual solver inputs against the editor trace.
    size=(n+len(m.body[0]))*12
    file=out/'room'/uid/'sf7.bin'
    offset=file.stat().st_size-sum(LENGTHS.values())*size
    for k,count in LENGTHS.items():
        if k==clip:
            break
        offset+=count*size
    original=np.memmap(file,'<f4','r',offset=offset,shape=(steps,n+len(m.body[0]),3))
    np.testing.assert_array_equal(x[:,m.pin],original[:,-n:][:,m.pin])
    np.testing.assert_array_equal(x[0],original[0,-n:])
    np.testing.assert_allclose(original[SETTLE,:-n]*1000,m.body[0],atol=.001,rtol=0)
    assert not m.geo.pairs(m.body[0].astype(float),[x[0].astype(float)*1000])[0,:2].any()
    control='batch'
    if group=='isolation':
        control=group
        vertices=np.load(out/'tracks'/f'{code}_{b}_{c}/skin.npy',mmap_mode='r')[0]
        idx=np.fromfile(folder/'input'/uid/'remote.body','i')[1:4]
        assert vertices[idx,2].max()+150<x[:,:,2].min()*1000
    elif code=='W44' and steps>132:
        control='confirm'
    _,ref=take(out/control,uid+'_rest',n)
    assert len(ref)>=steps
    np.testing.assert_allclose(ref[0],x[0],atol=1.e-6,rtol=0)
    x=x.astype(float)*1000
    ref=ref[:steps].astype(float)*1000
    data=dict(series=group,item=code,body=b,profile=profile,clip=key)
    zones=list(m.zones)
    marks=np.zeros((steps-SETTLE,len(zones),5))
    zero=m.y[0].astype(float)
    up=m.axis(0)
    samples=[]
    quality=[]
    diag=SAMPLES[key] if key in SAMPLES else [0,steps-SETTLE-1]
    for h in range(SETTLE,steps):
        i=h-SETTLE
        j=0 if still else i
        axis=up if still else m.axis(j)
        y=x[h]
        world=y[:,2]-ref[h,:,2]
        local=dot(y-m.y[j],axis)-dot(ref[h]-zero,up)
        raw=dot(y-m.y[j],axis)-dot(x[SETTLE]-zero,up)
        drift=dot(ref[h]-ref[SETTLE],up)
        vals=np.column_stack([local,world,raw,drift,y[:,2]-x[SETTLE,:,2]])
        for l,ids in enumerate(m.zones.values()):
            marks[i,l]=vals[ids].mean(0)
        if i not in diag:
            continue
        ratios=strain(m.g,y)
        base=strain(m.g,ref[h])
        quality.append(dict(**data,frame=i,**m.quality(j,y),
                            warp95=np.percentile(ratios[:,0],95),weft95=np.percentile(ratios[:,1],95),
                            bias95=np.percentile(ratios[:,2:],95),max_ratio=ratios.max()))
        for l,z in enumerate(zones):
            r=m.tris[z]
            a,w,live,d,live_z=marks[i,l]
            samples.append(dict(**data,frame=i,zone=z,n=len(m.zones[z]),axial_mm=a,world_mm=w,
                                live_mm=live,still_drift_mm=d,live_z_mm=live_z,
                                guide_z_mm=(m.y[j]-zero)[m.zones[z],2].mean(),
                                warp95=np.percentile(ratios[r,0],95),
                                **m.lower(j,y,ref[h],m.zones[z]),
                                warp_pp=100*(ratios[r,0]-base[r,0]).mean()))
    loc=marks[:,:,0]
    summary=dict(**data,control=control,initial_diff_mm=np.abs(x[0]-ref[0]).max(),frames=steps,dynamic=t['dynamic'][0],collider=t['proxy'][0],
                 mass_g=t['mass_kg'][-1]*1000,gpu_samples=int((t['gpu_ms']>0).sum()),
                 sub=t['sub'][-1],it=t['it'][-1],pin_mm=t['pin_mm'].max(),
                 body_mm=t['proxy_mm'].max(),body_pairs=max(q['body_pairs'] for q in quality),
                 self_pairs=max(q['self_pairs'] for q in quality))
    np.savez(out/'stage'/(group+'_'+case+'.npz'),marks=marks,zones=zones)
    peaks=[]
    for l,z in enumerate(zones):
        a=loc[:,l]
        peaks.append(dict(**data,zone=z,peak_mm=a.max(),peak_frame=a.argmax(),min_mm=a.min(),
                          min_frame=a.argmin(),tail_mm=a[-1],live_peak_mm=marks[:,l,2].max(),
                          still_end_mm=marks[-1,l,3],still_span_mm=np.ptp(marks[:,l,3])))
    print(group,case,summary['body_pairs'],summary['self_pairs'],flush=True)
    return [[summary],samples,quality,peaks]


def main(out):
    jobs=[(out,group,row) for group in ('batch','isolation','confirm') for row in plan(out,group)]
    with ProcessPoolExecutor(max_workers=6) as pool:
        groups=list(pool.map(measure,jobs))
    for k,name in enumerate(('runs','markers','quality','peaks')):
        save(out/'metrics'/(name+'.csv'),[r for group in groups for r in group[k]])


if __name__=='__main__':
    main(Path(sys.argv[1]))
