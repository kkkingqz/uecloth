"""Use the same opening and skin checks as P1, in Blender."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Slide'))
from model import Model, table, norm, rotate
from start import wrapped, tree, pairs, normals
from common import read_body, skinner
from fixture import sequence, sample


def check(p,a,z,k):
    m=Model(p,a,k)
    _,raw=read_body(p/k)
    soft=np.load(z/f'{k}_smooth.npy')
    move=skinner(m.top,soft)
    rows=[]
    for b in (0,38):
        for i in range(9):
            pose=m.pose(b,113*i/8)
            skin=move(pose)
            ref=m.skin(pose)
            new=len(pairs(tree(skin,m.tri),m.tri)-pairs(tree(ref,m.tri),m.tri))
            flip=int(((normals(skin,m.tri)*normals(ref,m.tri)).sum(1)<=0).sum())
            rows.append(dict(body=k,bend=b,key=i,extra_pairs=new,flips=flip,
                             depth=round(norm(soft-raw['vertices_cm']).max()*10,3)))
    table(z/f'{k}_skin.csv',rows)
    rows=[]
    for label in ('compact','filtered','joint','center'):
        folder=z/label/k
        values=np.memmap(folder/'readback.bin','<f4','r').reshape(-1,len(m.rest)+4*len(m.shirt),3)
        j=0
        for name,poses,_ in sequence(m,label):
            fails=0
            for pose in poses:
                shirt=values[j,-len(m.shirt):]
                fails+=int(not wrapped(m.g,shirt,m.joints(pose)))
                j+=1
            rows.append(dict(body=k,variant=label,clip=name,frames=len(poses),failed=fails))
        assert j==len(values)
    off=np.load(z/'filtered'/k/'offsets.npy')
    fails=0
    for b in (0,1):
        for i in range(9):
            pose=m.pose(38*b,113*i/8)
            base,r=m.patch(m.skin(pose))
            shirt=base+rotate(sample(off,[b,i/8]),r)
            fails+=int(not wrapped(m.g,shirt,m.joints(pose)))
    rows.append(dict(body=k,variant='filtered',clip='keys',frames=18,failed=fails))
    table(z/f'{k}_coverage.csv',rows)
    print(k,rows,flush=True)

if __name__=='__main__':
    *args,k=sys.argv[sys.argv.index('--')+1:]
    check(*map(Path,args),k)
