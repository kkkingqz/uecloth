"""Diagnostic only. What if only the original 1615 positions are retained?"""
from pathlib import Path
import sys
import numpy as np
from model import Model, table
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'PPFTee'))
from analyze import Checker


def compare(p, a, out, k):
    m = Model(p, a, k)
    folder = out/'480-fineShell'/k
    body = np.load(out/k/'input.npz')['body']
    points = np.load(folder/'blender_tee.npz')['positions_cm']
    check = Checker(out, m.g, m.tri)
    rows = []
    for i, raw in enumerate(points):
        phase = max(0, i-30)
        skin = body[phase].astype('f').astype(float)*100
        x = np.ascontiguousarray(raw[:len(m.shirt)], dtype='d')
        hits, folds, _ = check.check(x, skin, body[phase]*100)
        ratio, faces, edges = m.g.limits(x)
        rows.append(dict(body=k, index=i, phase=phase, hits=hits, folds=folds,
                         ratio=round(ratio,7), faces=faces, edges=edges))
    check.close()
    table(folder/'original_vertices.csv', rows)
    return dict(body=k, frames=len(rows), hits=sum(r['hits']>0 for r in rows),
                folds=sum(r['folds']>0 for r in rows), hits_top=rows[120]['hits'],
                ratio_top=rows[120]['ratio'], max_ratio=max(r['ratio'] for r in rows[30:]))


if __name__ == '__main__':
    p, a, out = map(Path, sys.argv[1:])
    table(out/'summary/original_vertices.csv', [compare(p,a,out,k) for k in 'BST'])
