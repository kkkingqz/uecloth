"""Identify both endpoints of new skin intersections in the arms/bend/return window."""
from pathlib import Path
import sys
import ctypes as ct
import numpy as np
from kinematics import audit,weight
from costs import read,save
from package_io import Package


def inspect(root):
    p = Package(root/'S/fit/package')
    rig = p.get('body')
    f = np.ascontiguousarray(rig['faces'],'i')
    zones = rig['zones'][rig['region_weights'][f].mean(1).argmax(1)]
    weights = (weight(rig,'L')+weight(rig,'R'))[f].max(1)
    ids = rig['gravity_ids']
    nv = len(rig['vertices_cm'])
    fn = ct.CDLL(str(root/'skin_events.so')).new_pairs
    fn.argtypes = [ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p]
    fn.restype = ct.c_int
    audit.init(p.path)
    events = []
    for label in ('S','S_0','S_25','S_50'):
        for repeat in range(2 if label=='S_50' else 1):
            dst = root/label/'live'/f'W09_W21_fast{repeat}'
            src = np.memmap(dst/'source.bin','f','r',shape=(390,1248+3*nv+6*len(ids)))
            skin = np.load(dst/'skin.npy',mmap_mode='r')
            rows = [r for r in read(dst/'geometry.csv') if r['stage']=='display'][36:198]
            assert len(rows)==162
            result = dict(variant=label,repeat=repeat,
                          inherited=sum(int(r['free_skin']) for r in rows),
                          loaded=sum(int(r['skin']) for r in rows),
                          added=sum(int(r['added']) for r in rows),weighted=0,both_weighted=0)
            pairs = {}
            for row in rows:
                n = int(row['added'])
                if not n:
                    continue
                i = int(row['tick'])
                t = src[i,:1248].astype(float).reshape(104,3,4)
                base,g,s = np.split(src[i,1248:].astype(float).reshape(-1,3)*10,[nv,nv+len(ids)])
                audit.ins.v = np.ascontiguousarray(audit.fix(audit.shell@audit.column(t)*10,t))
                base[ids]+=g
                base[ids]+=audit.cap(s-g,audit.ins.distance(base[ids]))
                x = skin[i].astype(float)*1000
                out = np.empty((n,2),'i')
                assert fn(len(f),f.ctypes.data,base.ctypes.data,x.ctypes.data,n,out.ctypes.data)==n
                result['weighted']+=int(np.count_nonzero(weights[out].max(1)>0))
                result['both_weighted']+=int(np.count_nonzero(weights[out].min(1)>0))
                for a,b in zones[out]:
                    key = '+'.join(sorted((a,b)))
                    pairs[key] = pairs.get(key,0)+1
            events.append(dict(**result,zones=' '.join(f'{k}={v}' for k,v in sorted(pairs.items()))))
    save(root/'skin_events.csv',events)


if __name__=='__main__':
    inspect(Path(sys.argv[1]))
