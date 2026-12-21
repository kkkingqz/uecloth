"""Create an editor room with one immutable seam topology per fit."""
from guide import folder,frames,Path,sys,np,PAIRS,MOTION,N,SETTLE
from axial_room import garment
from tracks import source,save
from cases import options
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from geometry import smooth

COUNT=217


def masks(ax,pair):
    code,b=pair.split('_')
    m,_,_=source(ax,code,b,MOTION[code])
    g,anchor=garment(ax,code,b)
    width=18. if code=='W21' else 40.
    end=260. if code=='W21' else 40.
    broad=m.held
    assert broad[anchor].all()
    narrow=anchor | (broad & (g['height_mm']<=end))
    graph=csr_matrix((g['rest']*1000,g['edges'].T),shape=(len(anchor),)*2)
    path=dijkstra(graph,directed=False,indices=np.flatnonzero(narrow),min_only=True)
    assert np.isfinite(path).all()
    return m,anchor,dict(wide=(broad,m.n['return_free']),band=(narrow,smooth(path/width)))


def files(ax,room,pair,mode,mask,w,content=None):
    uid=pair+'_'+('base' if mode=='wide' else mode)
    dst=room/uid
    dst.mkdir()
    src=ax/'room'/(pair+'_base')
    (dst/'fabric.txt').symlink_to(src/'fabric.txt')
    (dst/'clips.txt').write_text(f'Anny|{uid}|{uid}|L\nrest|rest|{COUNT}|0|0\nmove|move|{COUNT}|0|0\n')
    data=bytearray((src/'support.bin').read_bytes())
    n=len(mask)
    assert n==np.frombuffer(data,'i',4)[1]
    assert (w[mask]==0).all() and (w[~mask]>0).all() and w.max()==1
    np.frombuffer(data,'u1',n,16)[:]=mask
    np.frombuffer(data,'f',n,16+n)[:]=w
    (dst/'support.bin').write_bytes(data)
    if content:
        (dst/'sf7.bin').symlink_to(content)
    return uid


def write_frames(dst,m,skin,y):
    with dst.open('xb') as fp:
        np.array([0x31504653,1,60,2],'i').tofile(fp)
        for count,f in [(len(m.rest),m.f),(len(m.guide),m.g['f'])]:
            np.array([count,count,f.size],'i').tofile(fp)
            np.arange(count,dtype='i').tofile(fp)
            f.astype('i').tofile(fp)
            np.zeros((count,4),'f').tofile(fp)
        for key in ('rest','move'):
            for h in range(COUNT):
                j=0 if key=='rest' else min(max(0,h-SETTLE),len(skin)-1)
                (skin[j]*.001).astype('f').tofile(fp)
                (y[j]*.001).astype('f').tofile(fp)


def plans(batch,ax,catalog):
    lines=[]
    (batch/'input').mkdir(parents=True)
    for pair,mode,uid,profiles in catalog:
        (batch/'input'/uid).symlink_to(ax/'batch/input'/(pair+'_base'))
        for p in profiles:
            key,on,off=options(pair,p)
            for clip in ('rest','move'):
                n=N[MOTION[pair[:3]]]
                lines.append(f'{pair}_{mode}_{p}_{clip} {uid} {clip} full all {key} {n} 4 4 1 1 0 3 {on} {off}')
    (batch/'plan.txt').write_text('\n'.join(lines)+'\n')


def generate(out,ax):
    room=out/'room'
    room.mkdir()
    catalog=[]
    rows=[]
    for pair in PAIRS:
        m,anchor,layout=masks(ax,pair)
        skin=np.load(folder(ax,pair)/'skin.npy',mmap_mode='r')
        y=np.stack([np.load(out/'prepared'/pair/f'{i}.npy') for i in frames(pair)])
        start=m.geo.pairs(skin[0].astype(float),[y[0]])[0,:2]
        assert not start.any(),(pair,start)
        content=None
        for mode,(mask,w) in layout.items():
            uid=files(ax,room,pair,mode,mask,w,content)
            if not content:
                content=room/uid/'sf7.bin'
                write_frames(content,m,skin,y)
            catalog.append((pair,mode,uid,['normal','drop']))
            e=m.g['edges']
            seam=mask[e[:,0]]!=mask[e[:,1]]
            np.savez(out/'stage'/f'{pair}_{mode}.npz',pin=mask,w=w.astype('f'),anchor=anchor)
            rows.append(dict(pair=pair,mode=mode,anchor=anchor.sum(),held=mask.sum(),
                             blend=((w>0)&(w<1)).sum(),free=(w==1).sum(),edges=seam.sum()))
        print(pair,len(skin),flush=True)
    (room/'wardrobe.txt').write_text(''.join(f'{k}|{k}\n' for _,_,k,_ in catalog))
    save(out/'metrics/masks.csv',rows)
    plans(out/'main',ax,catalog)


if __name__=='__main__':
    generate(*[Path(s).resolve() for s in sys.argv[1:]])
