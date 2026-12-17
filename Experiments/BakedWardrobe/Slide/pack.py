"""Add an 18-shape corrective table to a copy of the P1 fixture.
The original pose matrices and both P1 reference offsets are preserved."""
from pathlib import Path
import sys
import numpy as np
from model import Model,rotate
from common import tracks


def pack(p,run,out,dest,k,order):
    m = Model(p,run,k)
    folder = dest/k
    folder.mkdir(parents=True)
    full = list(tracks(m.folder,1))
    data = (run/'local42'/k/'input.bin').read_bytes()
    magic,n,g,nf,ng,bones,count = np.frombuffer(data,'<i4',7)
    assert magic==0x32505254 and count==1207 and len(m.shirt)==g and len(m.rest)==n
    header_size = len(data)-int(count)*(2+12*int(bones))*4
    values = np.frombuffer(data,'<f4',offset=header_size).reshape(count,-1).copy()
    assert np.array_equal(values[:,2:],np.concatenate([t.reshape(len(t),-1) for _,t,_ in full]).astype('f'))
    values[:,:2] = np.concatenate([b for _,_,b in full])
    delta = np.empty((g,2,9,3))
    for row, (bend, variant) in enumerate(((0,'raise'),(38,order))):
        keys = np.load(out/f'{k}_{variant}_{bend}/shapes.npy')
        for i,shirt in enumerate(keys):
            pose = m.pose(bend,113*i/8)
            base,rot = m.patch(m.skin(pose))
            delta[:,row,i] = rotate(shirt-base,rot.transpose(0,2,1))
    assert np.allclose(delta[:,0,0],0,atol=1e-8)
    delta[:,0,0] = 0
    np.testing.assert_allclose(delta[:,1,0],m.delta[0],atol=1e-8)
    with (folder/'input.bin').open('xb') as f:
        np.array([0x33505254],'<i4').tofile(f)
        f.write(data[4:header_size])
        delta.astype('<f4').tofile(f)
        values.tofile(f)
    np.save(folder/'offsets.npy',delta)


if __name__=='__main__':
    p,run,out,order = sys.argv[1:]
    for k in 'BST':
        pack(Path(p),Path(run),Path(out),Path(out)/order,k,order)
