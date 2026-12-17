"""Offline control only. Move the cached garment with the recorded body triangles."""
from pathlib import Path
import sys

import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def basis(tri):
    def unit(v):
        length = np.linalg.norm(v,axis=1,keepdims=True)
        assert length.min()>1.e-10
        return v/length
    u = unit(tri[:,1]-tri[:,0])
    n = unit(np.cross(u,tri[:,2]-tri[:,0]))
    return np.stack((u,np.cross(n,u),n),axis=1)


def neighborhood(body,x):
    # Weighted rigid alignment on a fixed local patch. No dynamics or collisions.
    tree = KDTree(len(body))
    for i,v in enumerate(body):
        tree.insert(tuple(v),i)
    tree.balance()
    ids = np.array([[j for _,j,_ in tree.find_n(tuple(v),8)] for v in x])
    ref = body[ids]
    w = 1/np.maximum(np.sum((ref-x[:,None])**2,axis=2),1.e-10)
    w /= w.sum(1,keepdims=True)
    center = np.einsum('ij,ijk->ik',w,ref)
    weighted = (ref-center[:,None])*w[:,:,None]

    def transfer(vertices):
        points = vertices[ids].astype(float)
        origin = np.einsum('ij,ijk->ik',w,points)
        u,_,vh = np.linalg.svd(weighted.swapaxes(1,2) @ (points-origin[:,None]))
        u[:,:,-1] *= np.sign(np.linalg.det(u @ vh))[:,None]
        return origin+np.einsum('ni,nij->nj',x-center,u @ vh)

    return transfer


def attach(room,motion,target,path,mode):
    with (room/(path.stem+'.bin')).open('rb') as f:
        n,b,m,k = map(int,np.fromfile(f,'<i4',4))
        f.seek(12*(n+b),1)
        skin = np.fromfile(f,'<i4',3*m).reshape(-1,3)
    with path.open('rb') as f:
        pins = int(np.fromfile(f,'<i4',1)[0])
        f.seek((4+12*1261)*pins,1)
        x = np.fromfile(f,'<f4',3*n).reshape(-1,3).astype(float)
        f.seek(4*b,1)
        body = np.fromfile(f,'<f4',3*b).reshape(-1,3).astype(float)
        assert not f.read(1)
    tree = BVHTree.FromPolygons(body.tolist(),skin.tolist(),all_triangles=True)
    ids = [tree.find_nearest(tuple(v))[2] for v in x]
    faces = skin[ids]
    tri = body[faces]
    local = np.einsum('nij,nj->ni',basis(tri),x-tri[:,0])

    def transfer(vertices):
        current = vertices[faces].astype(float)
        return current[:,0]+np.einsum('nij,ni->nj',basis(current),local)

    if mode=='patch':
        transfer = neighborhood(body,x)
    np.testing.assert_allclose(transfer(body),x,atol=1e-8,rtol=0)
    for phase,count in [('walk',40),('lean',26)]:
        src = motion/(path.stem+'.'+phase)
        seq = np.memmap(src,'<f4','r').reshape(count,n+b,3)
        with (target/src.name).open('xb') as dest:
            for frame in seq:
                human = frame[n:]
                transfer(human).astype('<f4').tofile(dest)
                human.tofile(dest)


if __name__=='__main__':
    root,motion,target = map(Path,sys.argv[sys.argv.index('--')+1:-1])
    mode = sys.argv[-1]
    assert mode in ('face','patch')
    target.mkdir()
    for path in sorted((root/'Room').glob('basic_*_A.start')):
        attach(root/'Room',motion,target,path,mode)
        print(path.name,flush=True)
