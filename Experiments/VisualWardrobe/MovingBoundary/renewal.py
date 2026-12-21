"""One offline correction pass. Compare fixed and renewed garment partners on the same pilot."""
from boundary_room import (np,Path,sys,COUNT,SETTLE,PAIRS,MOTION,frames,folder,
                           smooth,files,masks,plans,save)
from pressure import poses,snapshot
from contact_results import friction,take
from material_motion import project
from tracks import dot,ProcessPoolExecutor
from layers import length
import shutil


def view(room,uid,clip,n,nb,mode='r'):
    file=room/uid/'sf7.bin'
    offset=file.stat().st_size-(2 if clip=='rest' else 1)*COUNT*(nb+n)*12
    return np.memmap(file,'<f4',mode,offset=offset,shape=(COUNT,nb+n,3))


def update(job):
    out,ax,fp,pair,preset,mode=job
    uid=f'{pair}_{mode}{preset}'
    room=out/'second_room'
    code=pair[:3]
    pilot=fp/('baseflow' if code=='W21' else 'edge')
    skin=np.load(folder(ax,pair)/'skin.npy',mmap_mode='r')
    rows=[]
    walk=poses(ax,pair)
    start=next(walk)
    m=start[0]
    n,nb=len(m.guide),len(m.rest)
    for clip in ('rest','move'):
        still=clip=='rest'
        action='rest' if still else MOTION[code]
        _,raw=take(pilot,f'{pair}_{preset}_{action}',n)
        data=view(room,uid,clip,n,nb,'r+')
        source=view(out/'room',pair+'_base',clip,n,nb)
        prev=None
        for i in frames(pair):
            _,_,pose,x,d,k=start if still or i==0 else next(walk)
            h=i+SETTLE
            y=raw[h].astype(float)*1000.
            old=skin[0 if still else i].astype(float)
            anchor=old[m.ids]
            if prev is None or mode=='renew':
                _,new_tri,new_w=m.geo.closest(y,anchor,m.geo.t)
            if prev is None:
                tri,w=new_tri,new_w
                held=np.full(len(anchor),k['held'])
            else:
                # The increment always belongs to one material point on both
                # frames. Changing triangle IDs must not apply a position jump.
                delta=dot(project(w,tri,y)-anchor,k['up'])-before
                held+=delta
            current=project(new_w,new_tri,y)-anchor
            gap=length(current)
            factor=1.-smooth((gap-4.)/14.)
            mu=friction(pair,preset,i)
            level=k['pressure']*factor
            bound=4.*level*min(1.,mu/.35)
            held=np.clip(held,-bound,bound)
            before=dot(current,k['up'])
            replacement=np.zeros(len(anchor),bool) if prev is None else ~np.any(
                tri[:,:,None]==new_tri[:,None,:],axis=(1,2))
            tri,w=new_tri,new_w
            prev=i
            # Ramp into the measured update after the same settling interval.
            alpha=float(smooth(i/12.))
            level=k['pressure']+alpha*(level-k['pressure'])
            grip=k['held']+alpha*(held-k['held'])
            controls=dict(k,pressure=level,local_held=grip[:,None])
            body,_,stats=snapshot(m,pose,x,d,controls)[3]
            if i==0:
                np.testing.assert_allclose(body,old,atol=.0002,rtol=0.)
            else:
                # Transport the already corrected V08.1 offset exactly once.
                data[h,:nb]=(body*.001).astype('f')
                data[h,nb:]=source[h,nb:]+(m.bind@(body-old))*.001
            rows.append(dict(pair=pair,mode=mode,preset=preset,clip=clip,frame=i,
                             new_patch_pct=100*replacement[m.core].mean(),
                             pilot_near_pct=100*(gap[m.core]<=5).mean(),
                             requested=m.weights@k['pressure'],effective=m.weights@level,
                             grip_rms_mm=np.sqrt(np.mean(grip[m.core]**2)),
                             change_mm=length(body-old).max(),**{key:stats[key] for key in
                             ('indent_mm','carry_mm','core_dyn_mm','total_cc','over_room_mm')}))
        data.flush()
    save(out/'stage'/(uid+'.csv'),rows)
    print(uid,len(rows),flush=True)


def generate(out,ax,fp):
    room=out/'second_room'
    room.mkdir()
    catalog=[]
    jobs=[]
    for pair in PAIRS:
        _,_,layout=masks(ax,pair)
        if pair=='W21_S':
            files(ax,room,pair,'wide',*layout['wide'],out/'room'/pair_base(pair)/'sf7.bin')
        for mode in ('fixed','renew'):
            for p in ('normal','drop'):
                uid=files(ax,room,pair,mode+p,*layout['band'])
                shutil.copyfile(out/'room'/pair_base(pair)/'sf7.bin',room/uid/'sf7.bin')
                catalog.append((pair,mode,uid,[p]))
                jobs.append((out,ax,fp,pair,p,mode))
    (room/'wardrobe.txt').write_text('W21_S_base|W21_S_base\n'+''.join(f'{k}|{k}\n' for _,_,k,_ in catalog))
    plans(out/'second',ax,catalog)
    with ProcessPoolExecutor(max_workers=8) as pool:
        list(pool.map(update,jobs))


def pair_base(pair):
    return pair+'_base'


if __name__=='__main__':
    generate(*[Path(s).resolve() for s in sys.argv[1:]])
