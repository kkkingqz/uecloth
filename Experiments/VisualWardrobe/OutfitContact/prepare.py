"""One skin for two fits. Body coordinates in mm until the UE boundary."""
from pathlib import Path
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from pressure import scaled
from tracks import source, save, SimpleNamespace, follow_skin, cap
from fit_surface import balance, volume
from inputs import Geometry, previous
from cases import MOTION
import model

FITS=model.fit
PAIRS=[code+'_'+b for b in 'SBT' for code in ('W44','W21')]


def norm(x):
    return np.linalg.norm(x,axis=-1)


def top(b):
    model.fit=FITS
    return model.Model('W09',b)


def combine(a,b,free,left,right):
    # Retain only the displacements, never add the unloaded animation twice.
    ids=np.union1d(a.ids,b.ids)
    base=free[ids]
    delta=left[ids]+right[ids]-2*base
    active=np.isin(ids,np.union1d(a.ids[a.active],b.ids[b.active]))
    room=np.full(len(ids),np.inf)
    for m in [a,b]:
        j=np.searchsorted(ids,m.ids[m.active])
        room[j]=np.minimum(room[j],m.depth[m.active])
    room=np.minimum(room,.8*a.ins.distance(base))
    excess=norm(delta)-room
    limited=delta*np.minimum(1.,room/np.maximum(1.e-8,norm(delta)))[:,None]
    press=limited*active[:,None]
    rim=limited-press
    faces=a.f[np.isin(a.f,ids).any(1)]
    u,v=balance(free,faces,ids,press,rim)
    body=free.copy()
    body[ids]+=u*press+v*rim
    dv=(volume(body[faces])-volume(free[faces]))/1000.
    residual=(norm(body[ids]-base)-room).max()
    assert residual<1.e-5 and abs(dv)<.005
    return body,dict(press=u,rim=v,clamped=int((excess>0).sum()),excess_mm=excess.max(),
                     volume_cc=dv,delta_outer_mm=norm(body-left).max(),delta_top_mm=norm(body-right).max())


def guide(m,pose,x,k,row):
    slide=row['used']*k['gain']*(k['travel']-k['held'])*m.fade[:,None]*(m.follow@(k['up']*m.w[:,None]))
    return follow_skin(m,pose,x,slide)


def prepare(job):
    out,ax,pair,lo,hi=job
    dst=out/'prepared'/pair

    code,b=pair.split('_')
    t=top(b)
    m,start,n=source(ax,code,b,MOTION[code])
    np.testing.assert_array_equal(m.rest,t.rest)
    np.testing.assert_array_equal(m.f,t.f)
    def store(name,count):
        return np.load(dst/(name+'.npy'),mmap_mode='r+')
    skin=store('skin',len(m.rest))
    inner=store('top',len(t.guide))
    solo=store('solo',len(t.guide))
    outer=store('outer',len(m.guide))
    # W09 is a close inner garment. The outer guide sees its actual triangles.
    both=Geometry(previous/'geometry.so',np.vstack([m.f,t.geo.t+len(m.rest)]),m.g)
    singles=np.load(ax/'tracks'/f'{pair}_{MOTION[code]}'/'skin.npy',mmap_mode='r')
    rows=[]
    for j in range(0 if code=='W44' else start,start+hi):
        pose=SimpleNamespace(matrix_cm=m.reader.data[j]['m'],step=j,reset=j==0 or (j==start and code=='W21'))
        x,d,_=m.reader.at(pose)
        ka=m.drive(pose,x,d)
        # W09 uses the very same pose and history, including the V08 bend stream.
        t.reader=m.reader
        kb=t.drive(pose,x,d)
        i=j-start
        if i<lo:
            continue
        left,_,a=scaled(m,pose,x,d,ka,1.)
        right,_,c=scaled(t,pose,x,d,kb,1.)
        np.testing.assert_allclose(left,singles[i],atol=.0002,rtol=0)
        free=x.copy()
        ix=np.flatnonzero(np.any(d!=0,axis=1))
        free[ix]+=cap(d[ix],m.ins.distance(x[ix]))
        body,row=combine(m,t,free,left,right)
        single=t.geo.correct(right,guide(t,pose,right,kb,c),t.warp)
        close=t.geo.correct(body,guide(t,pose,body,kb,c),t.warp)
        g=both.correct(np.vstack([body,close]),guide(m,pose,body,ka,a),m.warp)
        skin[i]=body
        inner[i]=close
        solo[i]=single
        outer[i]=g
        hit=t.geo.pairs(right,[single])[0]
        rows.append(dict(pair=pair,i=i,step=j,solo_body=hit[0],solo_self=hit[1],
                         top_shift_mm=norm(close-single).max(),**row))
        if i==lo or i==hi-1:
            print(pair,i,row,flush=True)
    return pair,rows


if __name__=='__main__':
    out,ax=map(lambda p:Path(p).resolve(),sys.argv[1:3])
    from tracks import CLIPS
    from inputs import patterns
    from tracks import rigs
    keys=sys.argv[3:] or PAIRS
    jobs=[]
    rows={k:[] for k in keys}
    for pair in keys:
        dst=out/'prepared'/pair
        dst.mkdir(parents=True)
        code,b=pair.split('_')
        n=CLIPS[MOTION[code]][2]
        nb=len(np.load(rigs/b/'rig.npz')['vertices_cm'])
        nt=len(np.load(patterns/'W09/pattern.npz')['mass'])
        ng=len(np.load(patterns/code/'pattern.npz')['mass'])
        for name,count in [('skin',nb),('outer',ng),('top',nt),('solo',nt)]:
            np.lib.format.open_memmap(dst/(name+'.npy'),'w+','<f4',(n,count,3))
        for block in np.array_split(np.arange(n),2 if code=='W44' else 3):
            jobs.append((out,ax,pair,int(block[0]),int(block[-1])+1))
    with ProcessPoolExecutor(max_workers=12) as pool:
        for pair,data in pool.map(prepare,jobs):
            rows[pair]+=data
            if len(rows[pair])==CLIPS[MOTION[pair[:3]]][2]:
                assert [r['i'] for r in rows[pair]]==list(range(len(rows[pair])))
                save(out/'prepared'/pair/'combined.csv',rows[pair])
                print('ready',pair,flush=True)
