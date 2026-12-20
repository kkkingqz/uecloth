"""Apply UE outputs to a shared skeletal surface in Anny mm. No reference trajectory input."""
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial.transform import Rotation
from prepare import AXES, skin

METHODS = ['static','spring','dynamics','spring_shape','dynamics_shape','follow_shape',
           'accel_shape','boost_shape','boost_direct']


def reconstruct(folder, out, source, basis, body, clip):
    model = dict(np.load(basis/body/'basis.npz'))
    ids = model['ids']
    rig = dict(np.load(source/body/'rig.npz'))
    m = np.load(source/body/'targets.npz')['m']
    src = folder/body/clip
    dest = out/body/clip
    dest.mkdir(parents=True)
    inp = np.fromfile(src/'anchors.bin','<f8').reshape(len(m),16,11)
    move = np.fromfile(src/'drivers.bin','<f4').reshape(len(m),2,5,16,3)
    raw = np.memmap(src/'shapes.bin','<f4','r',shape=(len(m),5,len(ids),3))
    assert raw.nbytes==(src/'shapes.bin').stat().st_size and np.isfinite(move).all()
    assert np.abs(move[0]).max()<1e-4 and (np.abs(move[:,0]).max((0,2,3))>.01).all()
    if not inp[:,:,10].any():
        np.testing.assert_array_equal(move[:,:,3],move[:,:,4])
    world = move[:,0,:,:,AXES].transpose(1,2,3,0).copy()*10
    local = move[:,1].astype(float)
    r = Rotation.from_quat(inp[:,:,3:7].reshape(-1,4)).as_matrix().reshape(len(m),16,3,3)
    np.testing.assert_allclose(np.einsum('fzij,fkzj->fkzi',r,local)*5.6,move[:,0]*10,atol=2e-5)
    region = csr_matrix(model['weights'])
    fields = np.stack([model['left'],model['supine'],-model['stand']],axis=1)
    skinning = skin(rig, ids).astype('f')
    scalar = -model['stand'][:,2:3]/5.6
    # Direct helpers use the same per-vertex vertical response magnitude.
    # Both paths share zone3 gravity. Only their dynamic part changes.
    stop = dest/'displacements.npy'
    values = np.lib.format.open_memmap(stop,mode='w+',dtype='f',shape=(len(m),len(METHODS),len(ids),3))
    worst=0.
    for i in range(len(m)):
        rot = m[i,:,:,:3].astype('f')
        bone = (skinning@rot.reshape(-1,9)).reshape(-1,3,3)
        g = region@(-rot[model['reps'],2,:])
        gravity = np.einsum('ni,nij->nj',g,fields)
        shape = np.asarray(raw[i])[:,:,[1,0,2]]*10
        if i%31==0 or i==len(m)-1:
            for k in range(5):
                v = region@local[i,k][:,AXES]
                check = np.einsum('ni,nij->nj',v,fields)
                worst=max(worst,np.abs(check-shape[k]).max())
        base = np.einsum('nij,nj->ni',bone,gravity)
        frame = values[i]
        frame[0] = base
        for j,k in ((1,0),(2,1),(8,4)):
            frame[j] = base + (region@world[i,k])*scalar
        frame[3:8] = base + np.einsum('nij,knj->kni',bone,shape)
        assert np.isfinite(frame).all()
    assert worst<.001
    values.flush()
    print(body,clip,len(m),'shape error mm',worst,flush=True)


if __name__=='__main__':
    inputs, out, motion, roll, basis = map(Path,sys.argv[1:6])
    for b in sys.argv[6:]:
        for clip, src in [('motion',motion),('roll',roll)]:
            reconstruct(inputs,out,src,basis,b,clip)
