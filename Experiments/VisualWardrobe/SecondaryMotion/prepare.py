"""Derive point drivers from rig weights and current skeletal transforms only."""
from pathlib import Path
import sys
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.sparse import csr_matrix

AXES = [1,0,2]  # Anny cm to UE cm as in V01.2


def skin(rig, ids):
    w = rig['weights'][ids].astype(float)
    w /= w.sum(axis=1, keepdims=True)
    return csr_matrix((w.ravel(),rig['indices'][ids].ravel(),np.arange(len(ids)+1)*w.shape[1]),
                      shape=(len(ids),len(rig['labels'])))


def anchors(rig, cache):
    ids = cache['ids']
    weights = cache['weights'].astype(float)*rig['mobility'][ids,None]
    weights /= weights.sum(axis=0)
    rest = np.c_[rig['vertices_cm'][ids], np.ones(len(ids))]
    w = skin(rig, ids)
    # Sum of weighted homogeneous points for each of the 104 bones per zone.
    return np.stack([w.T@(rest*z[:,None]) for z in weights.T])


def export(root, sources, basis, profiles):
    zones = None
    for body in profiles:
        path = root/body
        path.mkdir(parents=True)
        rig = dict(np.load(sources[0]/body/'rig.npz'))
        cache = dict(np.load(basis/body/'basis.npz'))
        assert len(cache['ids'])==26767
        if zones is None:
            zones = cache['zones']
            (root/'zones.txt').write_text(''.join(s+'\n' for s in zones))
        np.testing.assert_array_equal(cache['zones'],zones)
        np.testing.assert_array_equal(rig['zones'][1:],zones)
        coeff = anchors(rig, cache)
        np.save(path/'coeff.npy',coeff)
        with (path/'fields.bin').open('xb') as f:
            for w in cache['weights'].T:
                k = np.flatnonzero(w)
                # Local UE X,Y,Z correspond to supine, left and negative stand.
                for a in (cache['supine'],cache['left'],-cache['stand']):
                    rows = np.empty(len(k),dtype=[('i','<u4'),('cm','<f4',(3,))])
                    rows['i'] = k
                    rows['cm'] = a[k][:,AXES]*w[k,None]*.1
                    np.array(len(k),'<i4').tofile(f)
                    rows.tofile(f)
        for name, src in zip(('motion','roll'),sources,strict=True):
            dest = path/name
            dest.mkdir()
            m = np.load(src/body/'targets.npz')['m']
            pos = np.einsum('tbjk,zbk->tzj',m,coeff,optimize=True)
            r = m[:,cache['reps'],:,:3][:,:,AXES,:][:,:,:,AXES]
            q = Rotation.from_matrix(r.reshape(-1,3,3)).as_quat().reshape(len(m),16,4)
            # The additional drive follows the root only, like the V02.1 reference.
            root_pos = np.einsum('tij,zj->tzi',m[:,0],np.c_[pos[0],np.ones(16)])
            boost = np.zeros((len(m),16,1))
            if name=='motion':
                for j,zone in enumerate(zones):
                    boost[:,j,0] = dict(chest=.8,abdomen=.4,glute=.7,flank=.3,back=.2).get(zone.split('.')[0],0.)
            data = np.concatenate((pos[:,:,AXES],q,root_pos[:,:,AXES],boost),axis=2)
            assert np.isfinite(data).all()
            data.astype('<f8').tofile(dest/'anchors.bin')
            print(body,name,len(m),flush=True)
    (root/'profiles.txt').write_text(''.join(b+'\n' for b in profiles))


if __name__=='__main__':
    out, motion, roll, basis = map(Path,sys.argv[1:5])
    export(out,(motion,roll),basis,sys.argv[5:])
