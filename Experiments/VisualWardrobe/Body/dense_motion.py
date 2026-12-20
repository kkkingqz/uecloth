"""Audit the common SF7 stencil before knee, inertia or clothing corrections."""
import csv
import ctypes as ct
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import csr_matrix

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'BakedWardrobe'))
from motions import CLIPS, skinner


def skin_matrix(geometry):
    weights = geometry['weights'].astype(float)
    weights /= weights.sum(1, keepdims=True)
    r,slot = np.nonzero(weights)
    bone = geometry['indices'][r,slot]
    rest = np.c_[geometry['vertices_cm'],np.ones(len(weights))]
    values = rest[r]*weights[r,slot,None]
    return csr_matrix((values.ravel(),(np.repeat(r,4),(bone[:,None]*4+np.arange(4)).ravel())),
                      shape=(len(weights),4*len(geometry['labels'])))


def run(out, controls, body):
    src = out/body
    geom = dict(np.load(src/'neutral.npz'), **dict(np.load(src/'topology.npz')))
    dense = dict(np.load(controls/body/'rig.npz'))
    stencil = np.load(controls/'S/surface.npz')
    a = csr_matrix((stencil['weight'],stencil['ids'],stencil['start']),
                   shape=(len(dense['vertices_cm']),len(geom['vertices_cm'])))
    coarse = skin_matrix(geom)
    official = a @ coarse
    direct = skin_matrix(dense)
    slow = skinner(geom,geom['vertices_cm'])
    lib = ct.CDLL(str(out/'dense_pairs.so'))
    ptr = ct.c_void_p
    lib.create_surface.argtypes = [ct.c_int,ptr]
    lib.create_surface.restype = ptr
    lib.find_pairs.argtypes = [ptr,ptr,ct.c_int,ptr]
    lib.release_surface.argtypes = [ptr]
    lib.release_surface.restype = None
    faces = np.require(dense['faces'], dtype='i', requirements=['C'])
    mesh = lib.create_surface(len(faces),faces.ctypes.data)
    buf = np.empty((8192,2),dtype='i')
    cache = {}
    def check(points):
        v = np.ascontiguousarray(points*10.,dtype='d')
        assert np.isfinite(v).all()
        n = lib.find_pairs(mesh,v.ctypes.data,len(buf),buf.ctypes.data)
        assert n<=len(buf), n
        return set(map(tuple,buf[:n].tolist()))
    try:
        base = check(dense['vertices_cm'])
        with (src/'dense_frames.csv').open('w') as dst, (src/'dense_extra.csv').open('w') as fp:
            writer = csv.writer(dst,lineterminator='\n')
            extra = csv.writer(fp,lineterminator='\n')
            writer.writerow(['body','clip','frame','rest','lost','new','direct_delta_max_mm','vertex'])
            extra.writerow(['clip','frame','a','b'])
            extra.writerows(('neutral',-1,i,j) for i,j in sorted(base))
            for name in CLIPS:
                data = np.load(src/f'{name}.npz')
                for i,t in enumerate(data['transform_cm']):
                    key = t.tobytes()
                    if key not in cache:
                        mat = t.transpose(0,2,1).reshape(-1,3)
                        points = official @ mat
                        hits = check(points)
                        delta = np.linalg.norm(points-direct@mat,axis=1)*10
                        cache[key] = (len(base-hits),sorted(hits-base),float(delta.max()),int(delta.argmax()))
                    if i == int(data['peak']):
                        mat = t.transpose(0,2,1).reshape(-1,3)
                        np.testing.assert_allclose(official@mat,a@slow(t),atol=1.e-10,rtol=0)
                    lost,new,worst,vertex = cache[key]
                    writer.writerow([body,name,i,len(base),lost,len(new),round(worst,8),vertex])
                    extra.writerows((name,i,l,r) for l,r in new)
                dst.flush()
                print(body,name,len(base),len(cache),flush=True)
    finally:
        lib.release_surface(mesh)


if __name__=='__main__':
    run(Path(sys.argv[1]), Path(sys.argv[2]),sys.argv[3])
