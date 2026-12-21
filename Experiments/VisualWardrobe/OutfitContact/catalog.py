"""Pack the same L patterns into one full-resolution Chaos cloth per outfit."""
from pathlib import Path
import sys
import numpy as np
from shapely.geometry import MultiPoint
from shapely.geometry.polygon import orient
from axial_room import mesh, garment, SimpleNamespace, item, patterns, rigs
from cases import SETTLE,N,MOTION
from renewal import view

SEG=76
BELT_MM=665.
WIDTH=20.
COUNT=max(N.values())


def cases():
    for b in 'SBT':
        for code in ('W44','W21'):
            pair=code+'_'+b
            modes=['base','top','ghost']
            if code=='W44':
                modes+=['belt','triple']
            for mode in modes:
                yield pair+'_'+mode,pair,mode
            if b=='S':
                for mode in ['base','triple' if code=='W44' else 'top']:
                    yield pair+'_'+mode+'_again',pair,mode


def has_top(mode):
    return mode in ('top','ghost','triple')


def has_belt(mode):
    return mode in ('belt','triple')


def strip():
    tri=[]
    uv=[]
    for i in range(SEG):
        for r in range(2):
            a,b=r*SEG+i,r*SEG+(i+1)%SEG
            c,d=a+SEG,b+SEG
            tri.extend([[a,c,b],[b,c,d]])
            uv.extend([[(i,r),(i,r+1),(i+1,r)],[(i+1,r),(i,r+1),(i+1,r+1)]])
    return np.array(tri,'i'),np.array(uv)*[BELT_MM/SEG,WIDTH*.5]


def belt(x,y,band,top):
    # Only the opened position depends on fit. The metric in strip() is fixed.
    mid=y[band].mean(0)
    _,_,basis=np.linalg.svd(y[band]-mid,full_matrices=False)
    axis=basis[2]*np.sign(basis[2,2])
    u=np.array([1.,0.,0.])-axis[0]*axis
    u/=np.linalg.norm(u)
    frame=np.stack([u,np.cross(axis,u),axis])
    patch=(y[band]-mid)@frame.T
    samples=[patch[:,:2]]
    for p in (x,y,top):
        q=(p-mid)@frame.T
        # Exclude distant hands. Keep both lips of the 20 mm band.
        mask=(abs(q[:,2])<22)&(abs(q[:,:2])<abs(patch[:,:2]).max(0)+24).all(1)
        samples.append(q[mask,:2])
    line=orient(MultiPoint(np.vstack(samples)).convex_hull.buffer(5.),sign=1.).exterior
    ring=np.array([line.interpolate(i/SEG,normalized=True).coords[0] for i in range(SEG)])
    return np.vstack([np.column_stack((ring,np.full(SEG,z))) for z in (10.,0.,-10.)])@frame+mid


def files(out,ax,h,c5,pair,mode):
    code,b=pair.split('_')
    root=(c5 if b=='T' else h)/'room'
    uid=pair+'_'+mode
    dst=out/'room'/uid
    dst.mkdir()
    inputs=out/'main/input'/uid
    inputs.mkdir()
    src=root/(pair+'_band')
    g,band=garment(ax,code,b)
    t,_=item(patterns,'W09')
    rig=np.load(rigs/b/'rig.npz')
    nb=len(rig['vertices_cm'])
    n=len(g['mass'])
    top=has_top(mode)
    belt_on=has_belt(mode)
    base=view(root,pair+'_band','move',n,nb)
    if top:
        arrays=[np.load(out/'prepared'/pair/(key+'.npy'),mmap_mode='r') for key in ['skin','outer','top']]
    def data(j):
        if top:
            return [arr[min(max(j-SETTLE,0),len(arr)-1)] for arr in arrays]
        row=base[j]*1000
        return row[:nb],row[nb:],np.empty((0,3),'f')
    x,y,q=data(0)
    start=belt(x,y,band,q) if belt_on else np.empty((0,3))
    parts=[(g['f'],g['uv'][g['face_uv']])]
    if belt_on:
        f,uv=strip()
        parts.append((f+n,uv))
    if top:
        parts.append((t['f']+n+len(start),t['uv'][t['face_uv']]))
    total=n+len(start)+len(q)
    faces=np.vstack([f for f,_ in parts])
    # Ghost keeps the same loaded skin, inner display and outer guide. Omit
    # only W09 from the simulator. Its submitted vertices stay kinematic.
    active=parts[:-1] if mode=='ghost' else parts
    nsim=n if mode=='ghost' else total
    mesh(inputs/'full.mesh',SimpleNamespace(n=total),np.vstack([f for f,_ in active]),
         np.vstack([uv for _,uv in active])*.1,np.arange(nsim))
    (inputs/'all.body').symlink_to((ax/'batch/input'/(pair+'_base')/'all.body').resolve(strict=True))
    raw=(src/'support.bin').read_bytes()
    head=np.frombuffer(raw,'i',4).copy()
    assert head[1]==n
    head[1]=total
    pin=np.r_[np.frombuffer(raw,'u1',n,16),np.zeros(len(start),'u1'),np.ones(len(q),'u1')]
    w=np.r_[np.frombuffer(raw,'f',n,16+n),np.ones(len(start),'f'),np.zeros(len(q),'f')]
    (dst/'support.bin').write_bytes(head.tobytes()+pin.tobytes()+w.tobytes()+raw[16+5*n:])
    (dst/'fabric.txt').symlink_to((src/'fabric.txt').resolve(strict=True))
    (dst/'clips.txt').write_text(f'Anny|{uid}|{uid}|L\nmove|move|{COUNT}|0|0\n')
    with (dst/'sf7.bin').open('xb') as fp:
        np.array([0x31504653,1,60,1],'i').tofile(fp)
        for count,f in [(nb,rig['faces']),(total,faces)]:
            np.array([count,count,f.size],'i').tofile(fp)
            np.arange(count,dtype='i').tofile(fp)
            f.astype('i').tofile(fp)
            np.zeros((count,4),'f').tofile(fp)
        for j in range(COUNT):
            x,y,q=data(j)
            if not top:
                # Preserve the exact V09.1 solo and belt inputs.
                base[j].tofile(fp)
            else:
                (x*.001).astype('f').tofile(fp)
                (y*.001).astype('f').tofile(fp)
            (start*.001).astype('f').tofile(fp)
            (q*.001).astype('f').tofile(fp)
    print(uid,total,nsim,int((pin==0).sum()),flush=True)


def setup(out,ax,h,c5):
    (out/'room').mkdir()
    (out/'main/input').mkdir(parents=True)
    lines=[]
    menu=[]
    if out.name=='T':
        files(out,ax,h,c5,'W21_S','base')
        menu.append('W21_S_base')
    for name,pair,mode in cases():
        if pair[-1] not in out.name:
            continue
        uid=pair+'_'+mode
        if uid not in menu:
            files(out,ax,h,c5,pair,mode)
            menu.append(uid)
        n=N[MOTION[pair[:3]]]
        lines.append(f'{name} {uid} move full all base {n} 4 4 1 1 0 3 0 999\n')
    (out/'main/plan.txt').write_text(''.join(lines))
    (out/'room/wardrobe.txt').write_text(''.join(f'{u}|{u}\n' for u in menu))


if __name__=='__main__':
    setup(*[Path(p).resolve() for p in sys.argv[1:5]])
