"""Check pressure under a gap. Compare offsets of prepared shapes and following the skin."""
from fit_surface import *


def follow_skin(m,pose,body,slide):
    # One offset from the original, uncompressed fit. Preserve skin motion once.
    t=pose.matrix_cm.astype(float)
    rotation=(m.cloth@t[:,:,:3].reshape(104,9)).reshape(-1,3,3)
    return m.bind@body+mul(rotation,m.guide-m.bind@m.rest)+slide


def compare(job):
    out,key=job
    m=Model(key[:3],key[-1])
    _,info=item(patterns,key[:3])
    support=np.unique(np.concatenate([v for k,v in info['supports'].items() if k!='underband']))
    rows=[]
    targets=LOW if key.startswith('W44') else HIGH
    table=[r for r in csv.DictReader(open(out/'metrics'/(key+'.csv')))]
    scales={int(q['step']):float(q['used']) for q in csv.DictReader(open(out/'metrics/surface.csv'))
            if q['item']==key[:3] and q['body']==m.b and q['mode']=='total'}
    meridian=m.fade*(m.follow@m.w)*m.held
    meridian/=meridian.sum()
    tri=np.ascontiguousarray(m.geo.t[m.held_tri],dtype='i')
    for pose in motion(stream/'parts',m.b):
        i=pose.step
        if i not in targets: continue
        x,d,_=m.reader.at(pose)
        t=pose.matrix_cm.astype(float)
        m.ins.v=np.ascontiguousarray(m.fix(m.shell@column(t)*10,t))
        ix=np.flatnonzero(np.any(d!=0,axis=1))
        x[ix]+=cap(d[ix],m.ins.distance(x[ix]))
        with np.load(out/'samples'/f'{key}_{i}.npz') as sample:
            skin=x.copy()
            skin[m.ids]=sample['skin_mm'][3]
            cloth=sample['cloth_mm']
            current=cloth[3]
        # Same normal compression, transport and tangential residual, only offset changes.
        p=np.load(out/'cache'/(key+'.npy'),mmap_mode='r')[i]
        r=(m.cloth@t[:,:,:3].reshape(104,9)).reshape(-1,3,3)
        shift=m.p['return_xyz_mm']-m.bind@m.p['skin_mm']-(m.guide-m.bind@m.rest)
        scale=scales[i]
        follow=current-mul(r,shift)*((m.follow@p)*m.fade*scale)[:,None]
        locked=follow_skin(m,pose,skin,0.)
        zdir=unit(r[:,:,2])
        t0=(m.skin@t[:,:,:3].reshape(104,9)).reshape(-1,3,3)
        axis=unit(mul(t0,m.ax))
        up=unit(t0[:,:,2]-axis*dot(t0[:,:,2],axis)[:,None])
        row=table[i]
        slide=scale*float(row['offset_mm'])*m.fade[:,None]*(m.follow@(up*m.w[:,None]))*float(row['gain'])
        np.testing.assert_allclose(follow,follow_skin(m,pose,skin,slide),rtol=0,atol=.0001)
        corrected=m.geo.correct(skin,follow,m.warp)
        np.save(out/'samples'/f'{key}_{i}_follow.npy',corrected)
        control=m.geo.correct(skin,locked,m.warp)
        effect=dot(corrected-control,zdir)
        ref=np.load(out/'samples'/f'{key}_{i}_adjusted.npy')
        near=m.weights*p
        axis=unit(mul((m.skin@t[:,:,:3].reshape(104,9)).reshape(-1,3,3),m.ax))
        for name,body,y in [('free',x,ref[0]),('total',skin,ref[3]),('follow',skin,corrected)]:
            if name!='follow' and i not in (0,117,167,212,248,347,584,587,603,717,918): continue
            gap=m.geo.closest(body,y)[0]
            # Measure from the loaded skin to garment triangles as well. Do not assume that the
            # location predicted by the guide stayed in contact after adjusting the cloth.
            z=abs(m.geo.closest(y,body[m.ids],m.geo.t)[0])
            along=-dot(body[m.ids]-x[m.ids],axis)
            h=m.geo.pairs(body,[y])[0]
            held_hits=np.zeros((1,4),'i')
            m.geo.lib.compare_placement(len(m.f),m.f,body,len(y),len(tri),tri,1,y,held_hits)
            near_motion=meridian*(abs(gap)<=5)
            e=(strain(m.g,y)/m.envelope).max(1)
            rows.append(dict(item=key[:3],body=m.b,step=i,mode=name,inward_mm=m.weights@along,
                support_gap_mm=np.median(abs(gap[support])),contact=h[0],fold=h[1],
                held_pairs=held_hits[0,0],held_fold=held_hits[0,1],inside=(gap[m.held]<0).sum(),
                slip_mm=meridian@effect if name=='follow' else '',
                near_slip_mm=near_motion@effect/near_motion.sum() if name=='follow' and near_motion.sum()>0 else '',
                all_cap=e.max(),held_cap=e[m.held_tri].max(),pressure_weight=near.sum(),
                loaded_near5=near@(z<=5)/near.sum() if near.sum() else '',
                loaded_distance_mm=near@z/near.sum() if near.sum() else '',
                tension=m.weights@m.tension(y)))
    return rows


if __name__=='__main__':
    out=Path(sys.argv[1])
    with ProcessPoolExecutor(max_workers=6) as pool:
        save(out/'metrics/offsets.csv',[r for group in pool.map(compare,[(out,k+'_'+b)
            for b in 'SBT' for k in ('W44','W09')]) for r in group])
