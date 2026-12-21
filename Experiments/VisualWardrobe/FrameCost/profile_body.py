"""Short serial CPU cost probe on a known input, never a frame budget."""
from pathlib import Path
import sys,cProfile,pstats
import numpy as np
from live import Character,wp,Package

def probe(cache,source):
    wp.set_device('cuda:0')
    c=Character(Package(cache),'W09_W21')
    data=np.memmap(source,'f','r',shape=(390,1248+3*68558+6*26767))
    def tick(i):
        src=data[i].astype(float)
        x,g,s=np.split(src[1248:].reshape(-1,3)*10,[68558,68558+26767])
        c.tick(i,src[:1248].reshape(104,3,4),x,g,s,False,True)
    tick(0)
    prof=cProfile.Profile()
    prof.enable()
    for i in range(100,116):
        tick(i)
    prof.disable()
    pstats.Stats(prof).strip_dirs().sort_stats('tottime').print_stats(22)
if __name__=='__main__':
    probe(*map(Path,sys.argv[1:]))
