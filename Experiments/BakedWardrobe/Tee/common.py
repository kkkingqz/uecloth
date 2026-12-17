"""P1 only. All external geometry in cm except the Blender rest key."""
from pathlib import Path
import sys
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from motions import read_body, skinner, table

def norm(x):
    return np.linalg.norm(x, axis=-1)


class Metric:
    def __init__(self, source):
        g = np.load(source/'patterns/G1.npz')
        self.tri = g['faces'].astype('i')
        self.form = g['form_cm'].astype(float)
        self.support = g['support'].astype('i')
        self.uv = g['rest_uv_cm'].astype(float)
        self.inv = np.linalg.inv(self.uv[:, 1:])
        self.scale = np.array([1.30, 1.20])
        edges = np.stack([self.tri, np.roll(self.tri, -1, 1)], 2).reshape(-1, 2)
        self.edges, ids, counts = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True, return_counts=True)
        self.cap = np.full(len(self.edges), np.inf)
        np.minimum.at(self.cap, ids.ravel(), norm((self.uv-np.roll(self.uv, -1, 1))*self.scale).ravel())
        self.rim = self.edges[counts==1]

    def stretch(self, v):
        return norm(self.inv @ (v[self.tri[:, 1:]]-v[self.tri[:, :1]]))

    def limits(self, v):
        e = norm(v[self.edges[:, 0]]-v[self.edges[:, 1]])/self.cap
        r = self.stretch(v)/self.scale
        return max(r.max(), e.max()), int((r>1).any(1).sum()), int((e>1).sum())


def binding(top, rest, shirt, ids, weights, pose, rotation=False):
    """Independent numpy counterpart of UE's two rest bindings."""
    posed = skinner(top, rest)(pose)
    attached = np.repeat(shirt, 8, axis=0)
    subset = dict(weights=top['weights'][ids.ravel()], indices=top['indices'][ids.ravel()])
    lbs = skinner(subset, attached)(pose).reshape(len(ids),8,3)
    mean = lambda x: np.einsum('ni,nij->nj', weights, x)
    a, b = rest[ids], posed[ids]
    c, d = mean(a), mean(b)
    h = ((a-c[:,None])*weights[:,:,None]).transpose(0,2,1) @ (b-d[:,None])
    u, _, vh = np.linalg.svd(h)
    u[:,:,-1] *= np.sign(np.linalg.det(u@vh))[:,None]
    patch = d+np.einsum('ni,nij->nj',shirt-c,u@vh)
    result = np.stack([mean(lbs), patch])
    return (result, u@vh) if rotation else result


def tracks(folder, key):
    for name in ('stand','bend','arms_up','bend_arms','walk','turn','elbow'):
        data = np.load(folder/(name+'.npz'))
        m = data['transform_cm']
        u = data['envelope']
        bend = u*dict(bend=1, bend_arms=24/38).get(name,0)
        lift = u*dict(arms_up=1, bend_arms=78/113).get(name,0)
        yield name, m, np.stack([bend,np.minimum(lift/key,1)],1)
