"""Map raw panel vertices and their split edges to sewn simulation points."""
import numpy as np


def refine(t, labels):
    """Subdivide in panel space, keeping different UV islands on the same seam."""
    raw = np.sort(np.stack((t, np.roll(t, -1, 1)), axis=2)).reshape(-1, 2)
    pairs, index = np.unique(raw, axis=0, return_inverse=True)
    i,j,k = t.T
    a,b,c = index.reshape(-1,3).T+len(labels)
    faces = np.stack([np.column_stack(x) for x in
                      ((i,a,c), (a,j,b), (c,b,k), (a,b,c))], axis=1).reshape(-1,3)
    parents = np.vstack([np.repeat(np.arange(len(labels))[:,None], 2, axis=1), pairs]).astype('i')
    return dict(display_faces=faces.astype('i'), display_src=parents,
                display_sim=labels[parents])


def interpolate(values, pairs):
    """Equal weights for midpoint pairs. Duplicated IDs keep original vertices."""
    return .5*(values[pairs[:,0]]+values[pairs[:,1]])
