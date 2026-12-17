"""Compare signed vertex distances with P1 depth probes inside intersecting faces."""
import sys
from pathlib import Path
import numpy as np
import torch
from model import Model, table
from shape import Probe


def sample(p, a, out, case, k):
    folder = out/case/k
    model = Model(p, a, k)
    if "fine" in case:
        from common import Metric
        model.g = Metric(folder)
        model.shirt = np.load(folder/"shirt_cm.npy", mmap_mode="r")[0]
    model.g.tri = np.ascontiguousarray(model.g.tri)
    assert model.tri.flags.c_contiguous
    probe = Probe(out, model)
    data = np.load(out/k/'input.npz')
    body = data['body'].astype('f').astype(float)*100
    path = np.load(folder/'shirt_cm.npy')
    rows = []
    for idx in (0, 1, 30, 45, 72, 90, 120, 150, 180, 210):
        j = max(0, idx-30)
        y, x = body[j], path[idx]
        hits, folds, depth, worst = probe.test(y, x)[0]
        pts, normals = probe.planes(y, torch.from_numpy(x))
        separation = ((x-pts.numpy())*normals.numpy()).sum(1)*10
        rows.append(dict(body=k, case=case, index=idx, phase=j, hits=int(hits), folds=int(folds),
                         sampled_mm=round(depth, 5), worst_face=int(worst),
                         inside=int((separation < 0).sum()), min_vertex_mm=round(separation.min(), 5),
                         median_vertex_mm=round(np.median(separation), 5)))
    table(folder/'samples.csv', rows)
    print(rows[6])


if __name__ == '__main__':
    p, a, out, case, k = sys.argv[1:]
    sample(Path(p), Path(a), Path(out), case, k)
