"""P1 sampled penetration on intersecting steps, including off-frame contacts."""
from pathlib import Path
import sys
import numpy as np
from model import Model, table
from shape import Probe
from summary_vbd import read


def depths(p, a, out, k, case):
    folder = out/case/k
    m = Model(p, a, k)
    probe = Probe(out, m)
    body = np.load(out/k/'input.npz')['body'].astype('f')
    path = np.load(folder/'substeps_m.npy', mmap_mode='r')
    rows = []
    sub = int(case.split('-')[0])//60
    for r in read(folder/'substeps.csv'):
        if int(r['hits']) == 0:
            continue
        i = int(r['step'])
        j = min(int(float(r['phase'])), 179)
        u = float(r['phase'])-j
        y = body[j]+(body[j+1]-body[j])*u
        hits, _, depth, face = probe.test(y*100, path[i]*100)[0]
        rows.append(dict(step=i, phase=r['phase'], video=int(i%sub == 0), hits=int(hits),
                         depth_mm=round(depth, 5), worst_face=int(face)))
    dest = folder/'depth.csv'
    if rows:
        table(dest, rows)
    else:
        dest.write_text('step,phase,video,hits,depth_mm,worst_face\n')
    print(case, k, len(rows), max((r['depth_mm'] for r in rows), default=0))


if __name__ == '__main__':
    p, a, out, k, case = sys.argv[1:]
    depths(Path(p), Path(a), Path(out), k, case)
