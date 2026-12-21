"""Transfer the same V04.3 shape2/loose initial state without a target reference."""
import ctypes as ct
import sys
from pathlib import Path

import numpy as np
from inputs import previous, matrix, patterns, Geometry, Binding, anchored, item, strain
from measures import body_row, save
from compare import plans, inspect
from package_io import CODES, valid_body


def place(folder, name):
    assert valid_body(name) and name not in ('S','B','T')
    locator = ct.CDLL(str(previous/'locate.so')).locate_pairs
    ints = np.ctypeslib.ndpointer(np.int32, flags='C_CONTIGUOUS')
    doubles = np.ctypeslib.ndpointer(np.float64, flags='C_CONTIGUOUS')
    locator.argtypes = [ct.c_int,ints,doubles,ct.c_int,ints,doubles,ct.c_int,ints]
    locator.restype = ct.c_int
    metrics = {}
    for key in ['S','B','T',name]:
        with np.load((folder if key==name else matrix)/key/'rig.npz') as src:
            # Do not materialize any motion arrays in the original SF7 rigs.
            rig = {k:src[k] for k in ('vertices_cm','faces','labels','bone_heads_cm','waist_z','hips_z','bust_z')}
        metrics[key] = body_row(key, rig)
    dst = folder/name
    save(dst/'dimensions.csv', list(metrics.values()))
    x = np.ascontiguousarray(rig['vertices_cm'],float)*10
    rows = []
    for code in CODES:
        g, info = item(patterns,code)
        geo = Geometry(previous/'geometry.so',rig['faces'],g)
        support = np.unique(np.concatenate([v for k,v in info['supports'].items() if k!='underband']))
        plan = next(t for t in plans(code,name,list('SBT'),metrics) if t['method']=='shape2')
        estimates = []
        for donor in (plan['a'],plan['b']):
            with np.load(previous/'states'/f'{code}_{donor}.npz') as state:
                y = state['cloth']
                cage = Binding(geo,state['skin'],y).apply(x)['cage']
            estimates.append(anchored(g,y,cage,support)['loose'])
        w = plan['weight']
        p = (1-w)*estimates[0] + w*estimates[1]
        q = geo.correct(x,p,g['work_ratio'])
        _, z, _ = inspect(locator,geo,x,q)
        np.savez(dst/f'{code}_{name}_shape2_loose.npz', xyz_mm=z, ratios=strain(g,z),
                 gap_mm=geo.closest(x,z)[0])
        rows.append(dict(body=name,code=code,**plan))
        print(rows[-1],flush=True)
    save(dst/'initial.csv',rows)


if __name__ == '__main__':
    place(Path(sys.argv[1])/'body', sys.argv[2])
