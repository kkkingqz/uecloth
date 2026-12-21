"""Re-evaluate poses, shared skin, inner garment, outer guide and colliders in order."""
import sys
import json
from concurrent.futures import ProcessPoolExecutor
from library import Path, np, groups, ax, prior, view, rigs, SETTLE, dimensions, arrays, per_vertex, MOTION
from library import session_groups
session_groups()
sys.path.insert(0,str(Path(__file__).parents[1]))
from OutfitContact.prepare import top, source, guide, combine, SimpleNamespace, Geometry, previous, cap
from tracks import snapshot
from OutfitContact.cover import Cover

def configure(m,code,rows):
    params,work,limit=arrays(code,rows,m.g)
    m.warp=m.g['work_ratio']=work
    m.t0=m.tension(m.guide)
    m.envelope=np.where(np.isfinite(limit),limit,m.envelope)
    gain=m.back@per_vertex(m.g,params[:,8])
    thickness=per_vertex(m.g,params[:,6])
    return gain,thickness,np.minimum(limit,work)

def load(m,pose,x,d,k,local):
    gain=local[0]
    # Drive V08 with per-skin samples of the panel pressure. Keep the original anatomical limits.
    hold=float(m.weights@gain)
    k.update(pressure=k['pressure']*gain,held=k['held']*hold)
    return snapshot(m,pose,x,d,k)[3]

def offset(m,y,local,ref):
    f=m.g['f']
    a,b,c=y[f].transpose(1,0,2)
    n=np.zeros_like(y)
    for ids in f.T:
        np.add.at(n,ids,np.cross(b-a,c-a))
    n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1.e-9)
    n*=np.sign(((y-y.mean(0))*n).sum())
    return y+n*(local[1][:,None]-ref)*.5

def chunk(job):
    dst,uid,rows,lo,hi=job
    pair=uid[:5]
    code,b=pair.split('_')
    has=uid.endswith('_top')
    closed=groups[uid]=='closed'
    nb,n,_=dimensions(uid)
    data=view(dst/'room',uid,'move',n,nb,'r+')
    if has:
        t=top(b)
        inner=configure(t,'W09',rows)
    m,start,_=source(ax,code,b,MOTION[code])
    outer=configure(m,code,rows)
    if has:
        t.reader=m.reader
        both=Geometry(previous/'geometry.so',np.vstack([m.f,t.geo.t+len(m.rest)]),m.g)
    if closed:
        shell=Cover(np.load(rigs/b/'rig.npz'),np.load(prior/'prepared'/pair/'top.npy',mmap_mode='r')[0])
    trace=[]
    for j in range(0 if code=='W44' else start,start+hi):
        pose=SimpleNamespace(matrix_cm=m.reader.data[j]['m'],step=j,reset=j==0 or (j==start and code=='W21'))
        x,d,_=m.reader.at(pose)
        ka=m.drive(pose,x,d)
        if has:
            kb=t.drive(pose,x,d)
        i=j-start
        if i<lo:
            continue
        body,_,r=load(m,pose,x,d,ka,outer)
        q=np.empty((0,3))
        volume=r['total_cc']
        if has:
            right,_,s=load(t,pose,x,d,kb,inner)
            free=x.copy()
            ix=np.flatnonzero(np.any(d!=0,axis=1))
            free[ix]+=cap(d[ix],m.ins.distance(x[ix]))
            body,info=combine(m,t,free,body,right)
            volume=info['volume_cc']
            q=t.geo.correct(body,offset(t,guide(t,pose,body,kb,s),inner,1.72),inner[2])
        pre=offset(m,guide(m,pose,body,ka,r),outer,2.2)
        y=both.correct(np.vstack([body,q]),pre,outer[2]) if has else m.geo.correct(body,pre,outer[2])
        if closed:
            env=shell(body,q)
            y=m.geo.correct(env,y,outer[2])
            np.save(dst.parent/'cover'/pair/f'{i}.npy',env.astype('f'))
        data[i+SETTLE]=np.vstack([body,y,q])*.001
        if not i:
            data[:SETTLE]=data[SETTLE]
        trace.append([i,float(volume),float(r['indent_mm'])])
    print(uid,lo,hi,flush=True)
    return trace

def run(dst,uid,rows):
    count=dimensions(uid)[2]-SETTLE
    if groups[uid]=='closed':
        (dst.parent/'cover'/uid[:5]).mkdir(parents=True)
    jobs=[(dst,uid,rows,int(a[0]),int(a[-1])+1) for a in np.array_split(np.arange(count),6)]
    with ProcessPoolExecutor(max_workers=6) as pool:
        trace=np.vstack(list(pool.map(chunk,jobs)))
    np.savetxt(dst/'pose.csv',trace,delimiter=',',header='frame,volume_cc,indent_mm',comments='')

if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2],json.loads(Path(sys.argv[3]).read_text()))
