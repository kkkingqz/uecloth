"""V04.2. Static geometric transfers in mm. No target garment or dynamics here."""
from itertools import product
import ctypes as ct
import numpy as np
from scipy.spatial import cKDTree

def norm(x):
    return np.linalg.norm(x, axis=-1)


def unit(x):
    size = norm(x)
    if size.min() <= 1e-10:
        raise ValueError('degenerate local frame')
    return x/size[...,None]


def basis(tri):
    x = unit(tri[:,1]-tri[:,0])
    z = unit(np.cross(x, tri[:,2]-tri[:,0]))
    return np.stack([x,np.cross(z,x),z],axis=1)


def eval_frame(x, ids, weights, offset):
    t = x[ids]
    return np.einsum('ij,ijk->ik',weights,t)+np.einsum('ij,ijk->ik',offset,basis(t))


def averaging(tree, x):
    # Existing UE1.3 placement settings, now applied to a sewn drape.
    d, i = tree.query(x, 256)
    a = 1/(d*d+15**2)
    return i.astype('i'), a/a.sum(1,keepdims=True)


class Binding:
    def __init__(self, geo, skin, cloth):
        self.skin, self.cloth = skin, cloth
        gap, ids, w = geo.closest(skin,cloth)
        self.ids,self.w = ids,w
        patch = skin[ids]
        delta = cloth-np.einsum('ij,ijk->ik',w,patch)
        np.testing.assert_allclose(norm(delta),abs(gap),atol=1e-7)
        self.offset = np.einsum('ijk,ik->ij',basis(patch),delta)
        tree = cKDTree(skin)
        self.idw = averaging(tree,cloth)
        # 60 mm hexahedral lattice. Only the occupied cells have to be stored.
        grid = cloth/60.
        base = np.floor(grid)
        corners = np.array(list(product([0,1],repeat=3)))
        nodes, labels = np.unique((base[:,None]+corners).reshape(-1,3),axis=0,return_inverse=True)
        self.cell = labels.reshape(len(cloth),8)
        t = (grid-base)[:,None]
        self.weights = np.where(corners,t,1-t).prod(2)
        np.testing.assert_allclose(self.weights.sum(1),1.)
        np.testing.assert_allclose(np.einsum('ij,ijk->ik',self.weights,nodes[self.cell]*60),cloth,atol=1e-9)
        self.cage = averaging(tree,nodes*60)
        for y in self.apply(skin).values():
            np.testing.assert_allclose(y,cloth,rtol=0,atol=1e-8)

    def apply(self, target):
        d = target-self.skin
        def field(cache):
            ids, weights = cache
            return np.einsum('ij,ijk->ik',weights,d[ids])
        return dict(idw=self.cloth+field(self.idw),
                    bary=eval_frame(target,self.ids,self.w,self.offset),
                    cage=self.cloth+np.einsum('ij,ijk->ik',self.weights,field(self.cage)[self.cell]))


def project_weight(a,b,target,bindings):
    # Use corresponding unloaded skin vertices under either donor garment.
    ids = np.unique(np.concatenate([p.ids.ravel() for p in bindings]))
    vec = b[ids]-a[ids]
    return float(np.sum((target[ids]-a[ids])*vec)/np.sum(vec*vec))


class Geometry:
    def __init__(self, lib, faces, g):
        self.f = np.ascontiguousarray(faces,'i')
        self.t = np.ascontiguousarray(g['f'],'i')
        self.g = g
        self.lib = ct.CDLL(str(lib.resolve()))
        I = np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
        D = np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
        c = ct.c_int
        self.lib.nearest.argtypes = [c,I,D,c,D,D,I,D]
        self.lib.nearest.restype = None
        self.lib.compare_placement.argtypes = [c,I,D,c,c,I,c,D,I]
        self.lib.compare_placement.restype = None
        self.lib.place_directional.argtypes = [c,D,c,D,c,I,D,ct.c_double,c,c,I,D,c,I,D]
        self.lib.place_directional.restype = ct.c_double

    def closest(self,skin,points,faces=None):
        if faces is None:
            faces = self.f
        q = np.ascontiguousarray(points,float).reshape(-1,3)
        assert np.isfinite(q).all()
        n = len(q)
        dist, idx, w = np.empty(n),np.full(n,-1,'i'),np.empty_like(q)
        self.lib.nearest(len(faces),faces,skin,n,q,dist,idx,w)
        assert idx.min()>=0 and np.isfinite(w).all()
        return -dist,faces[idx],w

    def pairs(self,skin,points):
        p = np.ascontiguousarray(points,float)
        assert p.shape[1:] == (len(self.g['mass']),3) and np.isfinite(p).all()
        counts = np.zeros((len(p),4),'i')
        self.lib.compare_placement(len(self.f),self.f,skin,p.shape[1],len(self.t),
                                   self.t,len(p),p,counts)
        return counts

    def correct(self,skin,cloth,ratio):
        # Use the two-axis TRP geometric tool twice per face in the same pass:
        # first warp/weft then both bias directions. No temporary body pins.
        g = self.g
        p = np.array(cloth*.001,order='C',copy=True)
        v = np.ascontiguousarray(skin[self.f]*.001)
        e = np.ascontiguousarray(g['edges'],'i')
        # The old fitting tool also smooths and repairs clearance. Run those
        # operations alone for a control with exactly the same number of passes.
        caps = np.full(len(e),1e6)
        if ratio is None:
            mesh = np.empty((0,3),'i')
            gradient = np.empty((0,3))
        else:
            assert ratio.shape==(len(self.t),4) and (ratio>=1).all()
            # Constrain each triangle in its own material basis. A seam has
            # two rest lengths. Do not derive an additional cap from their mean.
            mesh = np.repeat(self.t,2,axis=0)
            coeff = g['direction_coeff']*1000/ratio[:,:,None]
            gradient = np.ascontiguousarray(np.concatenate([-coeff.sum(2,keepdims=True),coeff],axis=2))
        self.lib.place_directional(len(v),v,len(p),p,len(e),e,caps,.002,24,
                                   0,np.empty(0,'i'),np.empty((0,3)),len(mesh),mesh,gradient)
        assert np.isfinite(p).all()
        return p*1000
