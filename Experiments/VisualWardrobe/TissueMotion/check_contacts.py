"""Replay both sides of the comparison with SF7 collision diagnostics, no new solves."""
import csv
import ctypes as ct
from pathlib import Path
import sys

import numpy as np


def groups(rig, f):
    labels, ix, w = (rig[k] for k in ('labels', 'indices', 'weights'))
    mask = np.zeros(len(labels), 'i')
    for i, name in enumerate(labels):
        if name.startswith(('root', 'spine', 'pelvis')):
            mask[i] = 1
        elif name.startswith('upperleg'):
            mask[i] = 2
        elif name.startswith(('upperarm', 'lowerarm', 'wrist')):
            mask[i] = 3
    result = np.zeros(len(f), 'i')
    for i in range(0, len(f), 2048):
        face = f[i:i+2048]
        total = np.zeros((len(face), len(labels)))
        np.add.at(total, (np.arange(len(face))[:, None, None], ix[face]), w[face])
        result[i:i+len(face)] = mask[total.argmax(1)]
    return result


def inspect(src, dest, lib):
    ints = np.ctypeslib.ndpointer(np.int32, flags='C_CONTIGUOUS')
    xyz = np.ctypeslib.ndpointer(np.float64, ndim=3, flags='C_CONTIGUOUS')
    scan = ct.CDLL(str(lib)).inspect
    scan.argtypes = [ct.c_int]*3 + [ints, xyz, ct.c_int, ct.c_int, ints, xyz, xyz, ints, ints]
    scan.restype = None
    rig = np.load(src.parent/'rig.npz')
    f = np.ascontiguousarray(rig['faces'], 'i')
    cf = np.ascontiguousarray(np.load(src.parent/'Reserve.npz')['f'], 'i')
    group = groups(rig, f)
    t = np.load(src.parent/'targets.npz')
    p, c, ix = t['p'], t['c'], t['index']
    run = np.load(src/'trajectory.npz')
    ids, x = run['ids'], run['x']
    assert len(ix) == len(x) and len(ids) == 27069 and x.shape[1] == 27074
    assert f.min() >= 0 and f.max() < p.shape[1] and cf.min() >= 0 and cf.max() < c.shape[1]
    stats = np.zeros((len(ix), 9), 'i')
    for i in range(0, len(ix), 12):
        s = slice(i, i+12)
        target = np.ascontiguousarray(p[ix[s]], float)*1000
        core = np.ascontiguousarray(c[ix[s]], float)*1000
        actual = target.copy()
        actual[:, ids] = x[s, :len(ids)].astype(float)*1000
        scan(len(target), target.shape[1], len(f), f, target, core.shape[1], len(cf), cf,
             core, actual, group, stats[s])
    header = 'frame,target_self,skin_self,target_core,skin_core,target_hip,skin_hip,new_self,new_hip,new_arm'
    with dest.open('w') as file:
        w = csv.writer(file, lineterminator='\n')
        w.writerow(header.split(','))
        for i, row in enumerate(stats):
            w.writerow([i, *row])
    print(src, np.count_nonzero(stats, axis=0), flush=True)


if __name__ == '__main__':
    root, out = map(Path, sys.argv[1:3])
    for name in sys.argv[3:]:
        inspect(root/name, out/(name.replace('/', '_')+'.csv'), out/'pairs.so')
