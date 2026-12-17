"""Keep raw Blender output, then reuse the TRP size check to prepare fixed pose shapes."""
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Metric, norm, table, read_body, skinner, here
from start import reference, tree, pairs, wrapped, place


def freeze(p, out, k, clip):
    g = Metric(p)
    top, body = read_body(p/k)
    folder = out/k
    raw = np.load(folder/f'compressed_{clip}.npz')
    x, v = raw['shirt'], raw['skin']
    tri = top['faces']
    skin = tree(v,tri)
    motion = np.load(p/k/(('arms_up' if clip=='half' else clip)+'.npz'))['transform_cm'][int(raw['frame'])]
    heads = body['bone_heads_cm']
    joints = dict(zip(top['labels'], np.einsum('bij,bj->bi', motion, np.column_stack([heads, np.ones(len(heads))]))))
    rows = []
    for stage, shirt in [('blender', x), ('fixed', place(out, g, v[tri].copy(), x.copy(), finish=True))]:
        mesh = tree(shirt,g.tri)
        ratio, over, edges = g.limits(shirt)
        q = norm(shirt-x)*10
        row = dict(body=k, clip=clip, stage=stage, hits=len(mesh.overlap(skin)), folds=len(pairs(mesh,g.tri)),
                   ratio=round(float(ratio),6), over=over, edges=edges, wrapped=wrapped(g,shirt,joints),
                   delta50_mm=round(float(np.median(q)),4), delta95_mm=round(float(np.percentile(q,95)),4),
                   delta_max_mm=round(float(q.max()),4))
        rows.append(row)
        print(*row.values(), flush=True)
    table(folder/(clip+'_freeze.csv'), rows)
    np.savez(folder/(clip+'_fixed.npz'), shirt=shirt, skin=v)
    if clip != 'stand':
        return
    ref = np.load(p/'export/A.npz')['vertices_cm'].astype('f').astype(float)
    _, _, _, _, cut = reference(ref, tri.astype('i'), 'tee')
    skinning = skinner(top, v)
    for name in ('bend','arms_up'):
        t = np.load(p/k/(name+'.npz'))['transform_cm'][90]
        pose = skinning(t)
        draft = cut(pose)
        start = place(out, g, pose[tri].copy(), draft.copy())
        mesh = tree(start,g.tri)
        print('key start', k, name, g.limits(start), len(mesh.overlap(tree(pose,tri))), len(pairs(mesh,g.tri)), flush=True)
        np.savez(folder/(name+'_start.npz'), skin=pose, start=start)


if __name__=='__main__':
    p, out, clip = sys.argv[sys.argv.index('--')+1:]
    for k in 'BST':
        freeze(Path(p), Path(out), k, clip)
