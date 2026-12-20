"""Static preparation. Added geometry has its own rest metric. Lengths in mm."""
import sys,json
from pathlib import Path
import numpy as np

here=Path(__file__).resolve().parent
repo=here.parents[2]
matrix=repo/'Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments'
sf=repo/'Experiments/BakedWardrobe/SideFX'
N=76
LOOPS=8


def edge(g,h):
    mask=(g['panel']=='waistband') & np.isclose(g['uv'][:,1],h)
    u=g['uv'][mask,0]
    ids=g['labels'][mask][np.argsort(u)]
    assert ids[0]==ids[-1] and len(set(ids))==len(ids)-1
    return ids[:-1],np.sort(u)


def extras(g,mode,mm):
    top,u=edge(g,0)
    bottom,v=edge(g,g['uv'][g['panel']=='waistband',1].max())
    width=u[-1]
    n=len(g['start'])
    links={}
    def link(i,j,length,stiff):
        links[tuple(sorted((int(i),int(j))))]=(length*.001,stiff)
    m=g['panel']=='waistband'
    band=np.unique(g['labels'][m])
    start=g['start']*1000
    meta=dict(n=n,nf=len(g['f']),top=top,bottom=bottom,band=band,flat=width)
    if mode in ('belt','formed','webbing'):
        # A single closed belt, with a front take-up zone representing the buckle.
        # Only that zone changes length. No point on the belt is tied to a guide.
        assert len(top)==len(bottom)==N
        formed=mode=='formed'
        elastic=mode=='webbing'
        segments=N//2 if formed else N
        delta=np.full(segments,760./segments)
        adjust=np.arange(5,13) if formed else np.arange(11,27)
        if elastic:
            delta[:]=mm/segments
            adjust=np.empty(0,'i')
        else:
            delta[adjust]-=(760.-mm)/len(adjust)
        assert np.min(delta)>0 and np.isclose(delta.sum(),mm)
        center=start[band,:2].mean(0)
        def point(i,t,offset):
            q=(1-t)*start[top[i%N]]+t*start[bottom[i%N]]
            unit=q[:2]-center
            q[:2]+=offset*unit/np.linalg.norm(unit)
            return q
        verts=[]
        mass=[]
        faces=[]
        edges={}
        def add(p,kg):
            verts.append(p)
            mass.append(kg)
            return n+len(verts)-1
        def face(ids,uv):
            faces.append(ids)
            for j in range(3):
                e=tuple(sorted((ids[j],ids[j-1])))
                length=np.linalg.norm(np.subtract(uv[j],uv[j-1]))*.001
                if e in edges:
                    assert abs(edges[e]-length)<1.e-7
                edges[e]=length
        # Feed the already buckled belt through guides before releasing cloth.
        # Allocate the opened arc in proportion to the active material length.
        def feed(t):
            raw=np.array([point(i,t,7) for i in range(N)])
            if not formed:
                return raw
            curve=np.vstack([raw,raw[0]])
            arc=np.r_[0,np.cumsum(np.linalg.norm(np.diff(curve,axis=0),axis=1))]
            target=np.r_[0,np.cumsum(delta[:-1])]*arc[-1]/mm
            return np.column_stack([np.interp(target,arc,c) for c in curve.T])
        kg=.115 if formed else (.024 if elastic else .042)
        belt=np.array([[add(p,kg/(segments*3)) for p in feed(t)] for t in ((.17,.5,.83) if elastic else (.27,.5,.73))])
        for i,d in enumerate(delta):
            j=(i+1)%segments
            height=14 if elastic else 10
            for row in range(2):
                a,b=belt[row,[i,j]]
                c,e=belt[row+1,[i,j]]
                face([a,c,b],[(0,0),(0,height),(d,0)])
                face([b,c,e],[(d,0),(0,height),(d,height)])
            for ring in belt:
                for span in ((2,4) if formed else (3,7)):
                    arc=sum(delta[(i+k)%segments] for k in range(span))
                    link(ring[i],ring[(i+span)%segments],mm/np.pi*np.sin(np.pi*arc/mm),1250. if elastic else 2.e8)
        centers=np.round((np.arange(LOOPS)+.5)*N/LOOPS).astype(int)
        if elastic:
            centers=np.empty(0,'i')
            for j in range(0,N,2):
                link(top[j],belt[0,j],7.,150000.)
                link(bottom[j],belt[-1,j],7.,150000.)
        guides=[]
        for i in centers:
            strip=[]
            # Sew each tapered end into a material vertex on the original band.
            for t,off in [(0.,9.),(.14,15.),(.5,16.),(.86,15.),(1.,9.)]:
                p=point(i,t,off)
                lateral=point(i+1,t,off)-point(i-1,t,off)
                lateral*=5/np.linalg.norm(lateral)
                strip.append([add(p+u*lateral,.001/10) for u in (-1,1)])
            face([top[i],*strip[0]],[(5,-6),(0,0),(10,0)])
            for k,h in enumerate([7,12,12,7]):
                a,b=strip[k]
                c,d=strip[k+1]
                face([a,c,b],[(0,0),(0,h),(10,0)])
                face([b,c,d],[(10,0),(0,h),(10,h)])
            face([*(strip[-1][::-1] if formed else strip[-1]),bottom[i]],[(0,0),(10,0),(5,6)])
            guides.append(strip)
        g.update(start=np.vstack([g['start'],np.array(verts)*.001]),
                 f=np.vstack([g['f'],faces]).astype('i'),edges=np.vstack([g['edges'],list(edges)]).astype('i'),
                 mass=np.r_[g['mass'],mass],rest=np.r_[g['rest'],list(edges.values())])
        meta.update(rings=belt,guides=guides,centers=centers,delta=delta,buckle=adjust)
    elif mode in ('elastic','side'):
        # Spans connect sewn points. Keep all waist panel lengths and allowance.
        for row,coord in [(top,u),(bottom,v)]:
            for i in range(len(row)):
                dist=(coord[:-1]-coord[i])%width
                j=np.argmin(abs(dist-54))
                center=(coord[i]+dist[j]/2)%width
                if mode=='side' and abs((center+width/4)%(width/2)-width/4)>width/8:
                    continue
                factor=mm/width if mode=='elastic' else 2*mm/width-1
                link(row[i],row[j],dist[j]*factor,8500. if mode=='elastic' else 150000.)
    else:
        assert mode=='plain'
    meta.update(pairs=np.asarray(list(links),dtype='i').reshape(-1,2),
                extra=np.array(list(links.values())).reshape(-1,2))
    return meta


def prepare(folder,b,code,mode,mm,series):
    src=matrix/b
    g=dict(np.load(src/(code+'.npz')))
    meta=extras(g,mode,mm)
    with np.load(src/(code+'.npz')) as original:
        for k,v in g.items():
            np.testing.assert_array_equal(v[:len(original[k])] if v.ndim else v,original[k])
    np.savez(folder/(code+'.npz'),**g)
    np.savez(folder/'meta.npz',**meta)
    block=folder/'motion'
    block.mkdir()
    from place import audit
    import os
    cwd=Path.cwd()
    os.chdir(src)
    try:
        rig=np.load(src/'rig.npz')
        hits=audit(rig['vertices_cm'][None]*10,rig['faces'],g['start'][None]*1000,g['f'])[0]
        print('initial',hits,flush=True)
        assert not hits[:2].any()
    finally:
        os.chdir(cwd)
    motion(block,src,series)


def motion(block,src,series):
    clips={}
    arrays=[]
    start=0
    for name,idx in [('settle',0)]+series:
        path=src/f'block{idx}'
        if name=='settle':
            a,count=0,121
        elif name=='rest':
            a,count=0,61
        else:
            a,count=json.loads((path/'clips.json').read_text())[name.split('_again')[0]]
        with np.load(path/'targets.npz') as z:
            sl=slice(a,a+count)
            ids,inverse=np.unique(z['index'][sl],return_inverse=True)
            arrays.append((z['p'][ids],z['c'][ids],z['m'][sl],z['tail'][sl],inverse))
        clips[name]=[start,count]
        start+=count
    p,c,m,t,ix=zip(*arrays)
    index=np.concatenate([i+j for i,j in zip(ix,np.cumsum([0]+list(map(len,p))))])
    np.savez(block/'targets.npz',p=np.concatenate(p),c=np.concatenate(c),m=np.concatenate(m),
             tail=np.concatenate(t) if series else np.zeros(start,bool),index=index)
    (block/'clips.json').write_text(json.dumps(clips))
