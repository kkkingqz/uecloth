"""Preflight using the existing directional placement and static compression estimate."""
import sys
import ctypes as ct
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Metric, read_body, table, norm, here
sys.path.insert(0, str(here.parents[1]/'FittedBasics'))
from export import reference
from importlib.util import spec_from_file_location, module_from_spec
spec = spec_from_file_location('release', here.parents[1]/'GarmentRelease/prepare.py')
release = module_from_spec(spec)
spec.loader.exec_module(release)


def tree(v, tri):
    return BVHTree.FromPolygons(v.tolist(), tri.tolist(), all_triangles=True)


def pairs(t, tri):
    return {(i, j) for i, j in t.overlap(t) if i < j and set(tri[i]).isdisjoint(tri[j])}


def normals(v, tri):
    a, b, c = v[tri].transpose(1, 0, 2)
    return np.cross(b-a, c-a)


def compress(top, v, g, guide):
    # Static art control adapted from GarmentRelease/precompress.py.
    # Use the shallow limits, loading from positive transverse strain only.
    tri = top['faces']
    cap = release.caps(top)[0]
    ref = tree(guide, g.tri)
    w = np.zeros_like(v)
    np.add.at(w, tri.ravel(), np.repeat(normals(v, tri), 3, axis=0))
    w /= np.maximum(norm(w)[:, None], 1e-10)
    strain = np.clip((g.stretch(guide)[:, 0]-1)*6, 0, 1)
    depth = np.zeros(len(v))
    for i in np.flatnonzero(cap):
        pt, n, face, dist = ref.find_nearest(tuple(v[i]), .85)
        if pt is not None and np.dot(w[i], n)>0:
            depth[i] = cap[i]*.86*strain[face]*np.clip((.85-dist)/.48, 0, 1)
    a, b = np.concatenate([tri[:, [i, i-1]] for i in range(3)]).T
    for ratio in (.48, .35):
        depth += ratio*(np.bincount(a, weights=depth[b], minlength=len(v))/np.bincount(a).clip(1)-depth)
    return v-np.minimum(depth, cap)[:, None]*w


def place(out, g, body, v, finish=False, passes=1560):
    fit = ct.CDLL(str(out/('finish.so' if finish else 'search.so'))).place_directional
    I, P = ct.c_int, ct.c_void_p
    fit.argtypes = [I,P,I,P,I,P,P,ct.c_double,I,I,P,P,I,P,P]
    fit.restype = ct.c_double
    inv = g.inv/g.scale[None, :, None]
    gradient = np.concatenate([-inv.sum(2, keepdims=True), inv], axis=2).copy()
    targets = v[g.support].copy()
    ptr = lambda a: a.ctypes.data
    for array in (body, v, g.edges, g.cap, g.support, targets, g.tri, gradient):
        assert array.flags.c_contiguous and array.dtype in (np.int32, np.float64)
    fit(len(body), ptr(body), len(v), ptr(v), len(g.edges), ptr(g.edges), ptr(g.cap), .36 if finish else .46, passes,
        len(targets), ptr(g.support), ptr(targets), len(g.tri), ptr(g.tri), ptr(gradient))
    return (v*.01).astype('f').astype(float)*100


def wrapped(g, v, joints):
    # Check four openings around anatomical axes. Classify in the fixed cutting form.
    adj = {}
    for i,j in g.rim:
        adj.setdefault(i, []).append(j)
        adj.setdefault(j, []).append(i)
    seen = set()
    wraps = []
    for i in adj:
        if i in seen:
            continue
        loop = []
        while i not in seen:
            seen.add(i)
            loop.append(i)
            i = next((j for j in adj[i] if j not in seen), i)
        x, _, z = g.form[loop].mean(0)
        if abs(x)>15:
            side = '.L' if x>0 else '.R'
            p = joints['upperarm01'+side]
            axis = joints['lowerarm01'+side]-p
            axis = axis/norm(axis)
        else:
            p = joints['neck01' if z>40 else 'spine04']
            axis = np.array([0., 0., 1.])
        d = v[loop]-p
        d -= (d@axis)[:,None]*axis
        q = np.roll(d, 1, 0)
        wraps.append(abs(round(np.arctan2(np.cross(d,q)@axis, (d*q).sum(1)).sum()/(2*np.pi))))
    return wraps == [1]*4


def main(p, out):
    g = Metric(p)
    ref = np.load(p/'export/A.npz')['vertices_cm'].astype('f').astype(float)
    rows = []
    for k in 'BST':
        folder = out/k
        folder.mkdir(exist_ok=True)
        top, body = read_body(p/k)
        tri, v = top['faces'].astype('i'), body['vertices_cm']
        joints = dict(zip(top['labels'], body['bone_heads_cm']))
        faces, _, _, _, cut = reference(ref, tri, 'tee')
        assert np.array_equal(faces, g.tri) and np.array_equal(cut(ref).astype('f'), g.form)
        initial = pairs(tree(v, tri), tri)
        for mode in ('original', 'compressed'):
            skin = v if mode=='original' else compress(top, v, g, seed)
            seed = place(out, g, skin[tri].copy(), cut(skin).copy())
            shirt, mesh = tree(seed, g.tri), tree(skin, tri)
            peak, over, edges = g.limits(seed)
            row = dict(body=k, mode=mode, ratio=peak, over=over, edges=edges,
                       wrapped=wrapped(g, seed, joints), hits=len(mesh.overlap(shirt)),
                       folds=len(pairs(shirt, g.tri)), new_skin=len(pairs(mesh, tri)-initial),
                       flips=int(((normals(v,tri)*normals(skin,tri)).sum(1)<=0).sum()),
                       depth_mm=10*norm(skin-v).max())
            rows.append(row)
            print(row, flush=True)
            np.savez(folder/(mode+'.npz'), skin=skin, start=seed)
    table(out/'opening.csv', rows)
    for row in rows[1::2]:
        assert row['ratio']<=1 and row['wrapped'] and not any(row[s] for s in ('hits','folds','new_skin','flips')), row


if __name__ == '__main__':
    main(*map(Path, sys.argv[sys.argv.index('--')+1:]))
