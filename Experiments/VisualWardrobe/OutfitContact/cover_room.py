"""Keep the same top, rest metric, simulated particles and visible skin."""
from catalog import Path,sys,np,view,SETTLE,COUNT,garment,SEG,rigs
from shutil import copyfile

def pack(out,ax):
    base=out/'SB'
    target=out/'closed'
    room=target/'room'
    room.mkdir(parents=True)
    main=target/'main'
    main.mkdir()
    (main/'input').symlink_to((base/'main/input').resolve())
    (room/'W21_S_base').symlink_to((base/'room/W21_S_base').resolve())
    keys=['W21_S_base']
    lines=[]
    for line in (base/'main/plan.txt').read_text().splitlines(True):
        name,uid=line.split()[:2]
        if name not in ('W44_S_top','W44_B_top','W44_S_triple','W44_B_triple','W21_S_top'):
            continue
        lines.append(line)
        keys.append(uid)
        pair=uid[:5]
        src=base/'room'/uid
        dst=room/uid
        dst.mkdir()
        for key in ('support.bin','fabric.txt','clips.txt'):
            (dst/key).symlink_to((src/key).resolve())
        copyfile(src/'sf7.bin',dst/'sf7.bin')
        nb=len(np.load(rigs/pair[-1]/'rig.npz')['vertices_cm'])
        g,_=garment(ax,pair[:3],pair[-1])
        n=len(g['mass'])
        nv=np.fromfile(dst/'support.bin','i',4)[1]
        data=view(room,uid,'move',nv,nb,'r+')
        last=int(line.split()[6])-SETTLE-1
        prev=-1
        for k in range(COUNT):
            i=min(last,max(0,k-SETTLE))
            if i!=prev:
                q=np.load(out/'cover'/pair/f'{i}.npy')
                prev=i
            data[k,nb:nb+n]=q[nb:]*.001
        data.flush()
    (main/'plan.txt').write_text(''.join(lines))
    (room/'wardrobe.txt').write_text(''.join(f'{u}|{u}\n' for u in keys))


if __name__=='__main__':
    pack(*[Path(p).resolve() for p in sys.argv[1:3]])
