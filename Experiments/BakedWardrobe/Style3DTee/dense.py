"""Use the same intersection and transfer checks on subdivided G1."""
import sys
from pathlib import Path
import numpy as np

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent/'Slide'), str(here.parent/'VBDTee'), str(here.parent/'PPFTee')]
from model import Model
from common import Metric
from subdivide import split


def dense(p, a, out, k, case, blender):
    model = Model(p, a, k)
    folder = out/case/k
    source = dict(np.load(out/k/'input.npz'))
    data, pattern = split(source, dict(np.load(p/'patterns/G1.npz')))
    if blender:
        import bpy
        from blender import evaluate_mesh
        bpy.ops.wm.read_factory_settings(use_empty=True)
        model.g = Metric(folder)
        np.testing.assert_array_equal(model.g.tri, data['tri'])
        evaluate_mesh(model, out, k, case)
    else:
        from audit_vbd import audit_path
        (folder/'patterns').mkdir(exist_ok=True)
        np.savez(folder/'patterns/G1.npz', **pattern)
        g = Metric(folder)
        np.testing.assert_allclose(g.limits(data['start']*100)[0], model.g.limits(source['start']*100)[0])
        audit_path(p, out, k, case, model, g, data)


if __name__ == '__main__':
    blender = '--' in sys.argv
    p, a, out, k, case = sys.argv[-5:]
    dense(Path(p), Path(a), Path(out), k, case, blender)
