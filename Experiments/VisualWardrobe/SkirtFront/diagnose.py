"""Per-pass changes, labelled material profile, and timings from a fresh run."""
from panel import Path,sys,np,save,read,norm,Package

def chain(out,g):
    rows=[]
    front=g['panel'][g['face_uv'][:,0]]=='front'
    ids=np.unique(g['f'][front])
    for case in ('record_base','record_top'):
        path=out/case
        proxy={(r['stage'],int(r['tick'])):int(r['proxy_pairs']) for r in read(path/'proxy.csv')}
        with np.load(path/'stages.npz') as data:
            def pos(k):
                return data[k][:,ids].astype(float)*1000.
            raw=pos('solver')
            display=pos('display')
            a,b=np.unravel_index(norm(display-raw).argmax(),raw.shape[:2])
            prev='solver'
            for k in ['guide','solver','mix','fair','bridge','limits','waist','detail','display',
                      'guided','no_mix','no_anchor','reduced','blind','rate50_25']:
                if k not in data:
                    continue
                y=pos(k)
                ref='display' if k in ['guided','no_mix','no_anchor','reduced','blind','rate50_25'] else prev
                pairs=[proxy[k,t] for t in data['ticks']]
                rows.append(dict(case=case,stage=k,relative_to=ref,change_mm=norm(y-pos(ref)).max(),
                    solver_mm=norm(y-raw).max(),at_worst_mm=norm(y[a,b]-raw[a,b]),
                    vertex=ids[b],frame=data['ticks'][a]-36,proxy_frames=np.count_nonzero(pairs),
                    proxy_max=max(pairs)))
                prev=k
    save(out/'chain.csv',rows)

def plot(out,g):
    # Cut the *pattern* on u = 0 and follow the same material line on each mesh.
    uv=g['face_uv']
    uv=uv[g['panel'][uv[:,0]]=='front']
    edges=np.unique(np.sort(np.vstack([uv[:,[i,i-1]] for i in range(3)]),axis=1),axis=0)
    u=g['uv'][edges,0]
    edges=edges[(u.min(1)<=0)&(u.max(1)>0)]
    uv=g['uv'][edges]
    w=uv[:,0,0]/(uv[:,0,0]-uv[:,1,0])
    def blend(x):
        return x[:,0]+w[:,None]*(x[:,1]-x[:,0])
    order=blend(uv)[:,1].argsort()
    buf=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 402" font-family="sans-serif" fill="#19334c">',
         '<rect width="920" height="402" rx="10" fill="#f6f9fc"/>']
    def text(x,y,s,size=14,color='#19334c'):
        buf.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{s}</text>')
    text(28,33,'Профиль переда юбки  ·  Anny B, W09 + W44, L',22)
    text(28,59,'Линия середины выкройки в проекции сбоку. Узлы сетки через 50 мм. Перед тела слева.')
    colors=['#8799ab','#c14b28','#007968']
    for i,label in enumerate(['Chaos','Исходная коррекция','Сглаживание ×0,5 и выпрямление ×0,25']):
        text([28,153,413][i],89,label,16,colors[i])
    for col,(case,tick,title) in enumerate([('fast_top',77,'Быстрый присед  ·  кадр 41'),
                                           ('joined',248,'Медленный присед  ·  шаг 248')]):
        x0=30+col*452
        text(x0,124,title,17)
        with np.load(out/case/'stages.npz') as z:
            i,=np.flatnonzero(z['ticks']==tick)
            lines=[blend(z[k][i,g['labels'][edges]]*1000)[order,1:] for k in ('solver','display','rate50_25')]
        center=(np.vstack(lines).min(0)+np.vstack(lines).max(0))/2
        scale=1.42
        for x in range(-2,3):
            a=x0+205+x*50*scale
            buf.append(f'<path d="M{a} 146v226" stroke="#dae3eb"/>')
        for y in range(-1,2):
            buf.append(f'<path d="M{x0+7} {259+y*50*scale}h396" stroke="#dae3eb"/>')
        for line,color in zip(lines,colors):
            pts=(line-center)*[scale,-scale]+[x0+205,259]
            assert np.all(abs(pts-[x0+205,259])<[210,133])
            path=' '.join(f'{x:.1f},{y:.1f}' for x,y in pts)
            buf.append(f'<polyline points="{path}" stroke="{color}" stroke-width="2.6" fill="none"/>')
    (out/'profile.svg').write_text('\n'.join(buf+['</svg>\n']))

def timing(out):
    rows=[]
    for case in sorted(out.glob('*/*/geometry.csv')):
        d=case.parent
        geom=read(case)
        tr=read(d.parent/'main'/(d.name+'.csv'))
        w=read(d/'worker.csv')
        assert len(w)==len(tr)==len(geom)//4
        log=(d.parent/'main/run.log').read_text()
        assert 'hardware=1 timestamps=1 solver=CPU' in log and 'V07_COMPLETE' in log
        assert all(float(x['gpu_ms'])>0 for x in tr[36:])
        if 'joined' in d.name:
            assert [int(r['step']) for r in w if int(r['reset'])]==[0]
        for key,src in [('chaos_ms',tr),('gpu_ms',tr),('interval_ms',tr),('body_ms',w),
                        ('guide_ms',w),('display_gpu_ms',w),('display_ms',w)]:
            values=[float(r[key]) for r in src[36:]]
            rows.append(dict(case=d.name,field=key,n=len(values),median_ms=np.median(values),
                             p95_ms=np.percentile(values,95),peak_ms=max(values)))
    assert len(rows)==21
    save(out/'timing.csv',rows)

if __name__=='__main__':
    cache,out=map(Path,sys.argv[1:3])
    g=Package(cache).open('W44')[1][-1][0]
    chain(out,g)
    plot(out,g)
    if '--partial' not in sys.argv:
        timing(out)
