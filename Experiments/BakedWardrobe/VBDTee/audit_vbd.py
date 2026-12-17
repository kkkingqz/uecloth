"""Use the same P1 mesh tests and P1.3 video convention for Newton outputs."""
from pathlib import Path
import sys
import numpy as np
from model import Model, norm, table

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'PPFTee'))
from analyze import Checker


def audit(p, a, out, k, case):
    model = Model(p, a, k)
    g = model.g
    data = dict(np.load(out/k/'input.npz'))
    np.testing.assert_array_equal(data['tri'], g.tri)
    np.testing.assert_array_equal(data['faces'], model.tri)
    np.testing.assert_array_equal(data['rest'], np.load(a/'soft/shared_rest_m.npy'))
    audit_path(p, out, k, case, model, g, data)


def audit_path(p, out, k, case, model, g, data):
    folder = out/case/k
    motion = dict(np.load(p/k/'arms_up.npz'))
    sub = int(case.split("-")[0])//60
    path = np.load(folder/'substeps_m.npy')
    assert path.shape == (210*sub+1, len(g.form), 3)
    np.testing.assert_array_equal(path[0], data['start'].astype('f'))
    np.testing.assert_array_equal(path[::sub].astype(float)*100, np.load(folder/'shirt_cm.npy'))
    body = data['body'].astype('f')
    check = Checker(out, g, model.tri)
    samples, frames = [], []
    for i, raw in enumerate(path):
        j, t = divmod(max(1, i-30*sub)-1, sub)
        u = (t+1)/sub if i > 30*sub else 0.
        phase = j+u
        actual = (body[j]+(body[j+1]-body[j])*u).astype(float)*100
        target = ((1-u)*data['body'][j]+u*data['body'][j+1])*100
        x = raw.astype(float)*100
        hits, folds, nominal = check.check(x, actual, target)
        ratio, faces, edges = g.limits(x)
        row = dict(step=i, phase=phase, hits=hits, folds=folds, target_hits=nominal,
                   body_error_mm=round(norm(actual-target).max()*10, 7),
                   ratio=round(ratio, 7), over=int(ratio > 1), faces=faces, edges=edges)
        samples.append(row)
        if i%sub == 0:
            f = int(phase)
            cuff, side, hem = model.shifts(motion['transform_cm'][f], target, x[:len(model.shirt)])
            grad = g.inv@(x[g.tri[:, 1:]]-x[g.tri[:, :1]])
            lengths = norm(grad)
            shear = (grad[:, 0]*grad[:, 1]).sum(1)/np.maximum(lengths.prod(1), 1e-12)
            frames.append(dict(**row, index=i//sub, angle=round(motion['envelope'][f]*113, 4),
                               across=round(lengths[:, 0].max(), 6), along=round(lengths[:, 1].max(), 6),
                               shear95=round(np.percentile(np.rad2deg(np.arcsin(abs(shear).clip(0, 1))), 95), 5),
                               cuff_mm=round(cuff, 3), side_mm=round(side, 3), hem_mm=round(hem, 3)))
    check.close()
    table(folder/'substeps.csv', samples)
    table(folder/'frames.csv', frames)
    print(case, k, 'hit/fold samples', *[sum(row[key] > 0 for row in samples) for key in ('hits', 'folds')])
    for i in (30, 120, 210):
        print(frames[i])


if __name__ == '__main__':
    p, a, out, k, case = sys.argv[1:]
    audit(Path(p), Path(a), Path(out), k, case)
