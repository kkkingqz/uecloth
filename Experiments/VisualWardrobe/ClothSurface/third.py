"""Independent V08.4 band input for the third Anny. No use of the V11 reserve."""
from boundary_room import (files,masks,plans,write_frames,folder,frames,Path,np,sys)
from guide import ProcessPoolExecutor,correct


def create(out,ax,h):
    room=out/'room'
    room.mkdir()
    catalog=[]
    pairs=['W21_T','W44_T']
    for pair in pairs:
        (out/'prepared'/pair).mkdir(parents=True)
    with ProcessPoolExecutor(max_workers=8) as pool:
        list(pool.map(correct,[(out,ax,p,i) for p in pairs for i in frames(p)]))
    for pair in pairs:
        skin=np.load(folder(ax,pair)/'skin.npy',mmap_mode='r')
        y=np.stack([np.load(out/'prepared'/pair/f'{i}.npy') for i in frames(pair)])
        m,anchor,layout=masks(ax,pair)
        pin,w=layout['band']
        uid=files(ax,room,pair,'band',pin,w)
        write_frames(room/uid/'sf7.bin',m,skin,y)
        catalog.append((pair,'band',uid,['normal','drop']))
        print(pair,len(y),len(pin),pin.sum(),flush=True)
    (room/'W21_S_base').symlink_to(h/'room/W21_S_base')
    (room/'wardrobe.txt').write_text('W21_S_base|W21_S_base\n'+''.join(f'{u}|{u}\n' for _,_,u,_ in catalog))
    plans(out/'main',ax,catalog)


if __name__=='__main__':
    create(*[Path(k).resolve() for k in sys.argv[1:]])
