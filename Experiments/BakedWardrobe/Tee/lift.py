"""Move the guide in short pose increments to avoid folding the sleeve through the armpit."""
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Metric, norm, table, read_body, skinner
from start import tree, pairs, place
from attachment import neighborhood


def lift(p, out, k):
    g = Metric(p)
    top, _ = read_body(p/k)
    fixed = np.load(out/k/'stand_fixed.npz')
    v, shirt = fixed['skin'], fixed['shirt']
    apply = skinner(top, v)
    transforms = np.load(p/k/'arms_up.npz')['transform_cm']
    for frame in [27,33,38,42,46,51,57,90]:
        pose = apply(transforms[frame])
        moved = neighborhood(v,shirt)(pose)
        shirt = place(out, g, pose[top['faces']].copy(), moved.copy(), True, 300 if frame<90 else 1560)
        v = pose
        mesh = tree(shirt, g.tri)
        peak = g.limits(shirt)[0]
        hits = len(tree(v,top['faces']).overlap(mesh))
        folds = len(pairs(mesh, g.tri))
        print(k, frame, peak, hits, folds, flush=True)
    np.savez(out/k/'lift.npz', skin=v, start=shirt)


if __name__=='__main__':
    p, out, k = sys.argv[sys.argv.index('--')+1:]
    lift(Path(p), Path(out), k)
