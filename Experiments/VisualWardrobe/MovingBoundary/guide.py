"""Single V08.1 follow offset, total surface, V04 directional correction in mm."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import sys,time
from axial_room import np,Geometry,previous,rigs,patterns,item
from cases import MOTION,PAIRS,N,SETTLE


def folder(root,pair):
    return root/'tracks'/f'{pair}_{MOTION[pair[:3]]}'


@lru_cache(maxsize=4)
def setup(ax,pair):
    path=folder(ax,pair)
    g,_=item(patterns,pair[:3])
    geo=Geometry(previous/'geometry.so',np.load(rigs/pair[-1]/'rig.npz')['faces'],g)
    return geo,[np.load(path/(k+'.npy'),mmap_mode='r') for k in ('skin','guide','slide')]


def correct(job):
    out,ax,pair,i=job
    geo,(skin,guide,slide)=setup(ax,pair)
    raw=guide[i].astype(float)+slide[i]
    y=geo.correct(skin[i].astype(float),raw,geo.g['work_ratio'])
    np.save(out/'prepared'/pair/f'{i}.npy',y.astype('f'))
    return pair,i


def frames(pair):
    return range(N[MOTION[pair[:3]]]-SETTLE)


if __name__=='__main__':
    out,ax=map(Path,sys.argv[1:])
    for pair in PAIRS:
        (out/'prepared'/pair).mkdir(exist_ok=True)
    jobs=[(out,ax,pair,i) for pair in PAIRS for i in frames(pair)
          if not (out/'prepared'/pair/f'{i}.npy').exists()]
    start=time.monotonic()
    with ProcessPoolExecutor(max_workers=10) as pool:
        for pair,i in pool.map(correct,jobs):
            if i%10==0 or i==frames(pair)[-1]:
                print(pair,i,round(time.monotonic()-start,1),flush=True)
