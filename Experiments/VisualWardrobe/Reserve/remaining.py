"""Locate the remaining skin defects at the worst frame of each combined clip."""
import ctypes as ct
from collections import Counter
import sys
from pathlib import Path
import numpy as np
from motion import ORDER,CLIPS,read_mesh,compose,drive,skin_matrix,column,table
from replay import restore
from report import read


def locate(src,ue,root,b):
    folder=root/b
    rig=np.load(src/b/'topology.npz')
    data=dict(np.load(folder/'joints.npz'))
    f=np.ascontiguousarray(np.load(src/b/'dense.npz')['faces'],dtype='i')
    pts,ref,w,_=read_mesh(ue/'shared.bin',True)
    v=pts[ORDER.index(b)].astype(float)*10
    mat=skin_matrix(dict(vertices_cm=v/10,labels=rig['labels'],**w))
    binding=compose(ref[ORDER.index(b)],rig['parents'])
    lib=ct.CDLL(str(root/'pairs.so'))
    lib.create_surface.restype=ct.c_void_p
    ptr=ct.c_void_p
    handle=ptr(lib.create_surface(len(f),ptr(f.ctypes.data)))
    pairs=np.empty((8192,2),'i')
    frames=read(folder/'combined.csv')
    def tests(clip,frame):
        t=np.load(src/b/(clip+'.npz'))['transform_cm'][frame:frame+1]
        pose=drive(t,rig['parents'],binding)[0][0]
        skin=restore(data,'skin',(mat@column(pose))*10,v,pose)
        n=lib.find_pairs(handle,ptr(skin.ctypes.data),len(pairs),ptr(pairs.ctypes.data))
        assert 0<=n<=len(pairs)
        return set(map(tuple,pairs[:n]))
    labels=rig['labels']
    def bone(triangle):
        ids=f[triangle]
        total=np.bincount(w['indices'][ids].ravel(),weights=w['weights'][ids].ravel())
        return labels[total.argmax()]
    base=tests('stand',0)
    for key in CLIPS:
        row=max((r for r in frames if r['clip']==key),key=lambda r:int(r['skin_self']))
        i=int(row['frame'])
        found=tests(key,i)
        assert len(found)==int(row['skin_self'])
        extra=Counter(tuple(sorted((bone(a),bone(b)))) for a,b in found-base)
        yield dict(body=b,clip=key,frame=i,rest_pairs=len(base),total=len(found),
                   extra=len(found-base),lost=len(base-found),
                   dominant=' '.join(f'{x}/{y}={z}' for (x,y),z in extra.most_common(3)))
    lib.release_surface(handle)


if __name__=='__main__':
    src,ue=map(Path,sys.argv[1:3])
    root=Path.cwd()
    table(root/'summary/remaining.csv',[r for b in sys.argv[3:] for r in locate(src,ue,root,b)])
