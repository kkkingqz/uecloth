"""Diagnostic alternatives when Blender loses sleeve contact during lift."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Metric, read_body, skinner, table, norm
from start import tree, pairs, place, reference, wrapped

def main(p, out):
    g = Metric(p)
    ref = np.load(p/'export/A.npz')['vertices_cm'].astype('f').astype(float)
    rows = []
    for k in 'BST':
        top, body = read_body(p/k)
        tri = top['faces'].astype('i')
        _, _, _, _, cut = reference(ref, tri, 'tee')
        fixed = np.load(out/k/'stand_fixed.npz')
        skin = skinner(top,fixed['skin'])
        heads = body['bone_heads_cm']
        track = np.load(p/k/'arms_up.npz')
        for i in (33,38,42,90):
            matrix = track['transform_cm'][i]
            v = skin(matrix)
            joints = dict(zip(top['labels'], np.einsum('bij,bj->bi',matrix,np.column_stack([heads,np.ones(len(heads))]))))
            x = cut(v)
            shirt = place(out,g,v[tri].copy(),x.copy())
            mesh = tree(shirt,g.tri)
            r, over, edges = g.limits(shirt)
            row = dict(body=k, frame=i, lift=track['envelope'][i]*113, hits=len(mesh.overlap(tree(v,tri))),
                       folds=len(pairs(mesh,g.tri)), ratio=r, over=over, edges=edges, wrapped=wrapped(g,shirt,joints))
            print(*row.values(), flush=True)
            rows.append(row)
            np.savez(out/k/f"direct{i}.npz", skin=v, shirt=shirt)
            if i == 42:
                assert not row['hits'] and not row['folds'] and row['wrapped'] and r<=1
                np.savez(out/k/'half_start.npz', skin=v, start=shirt)
    table(out/'direct_keys.csv',rows)

if __name__=='__main__':
    main(*map(Path, sys.argv[sys.argv.index('--')+1:]))
