"""Offline guide poses. Rebind to the posed surface, apply a graded tangential offset,
then reuse P1's geometric opening constraints. No cloth dynamics or frame history in UE."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from model import Model, norm, table, rotate
from start import tree, pairs, place, wrapped, normals
from attachment import neighborhood

def offset(m,pose,x,mode):
    axis, up = m.directions(pose)
    u,_,z = m.g.form.T
    side = np.clip(abs(u)/14,0,1)**2
    torso = np.clip((51-z)/16,0,1)*(1-m.arm)
    d = np.zeros_like(x)
    if mode in ('sleeve','both'):
        d += 3.0*m.arm[:,None]*axis
    if mode in ('hem','both'):
        d += ((5+7*side)*torso)[:,None]*up
    n = np.zeros_like(x)
    np.add.at(n,m.g.tri.ravel(),np.repeat(normals(x,m.g.tri),3,0))
    n /= np.maximum(norm(n)[:,None],1.e-10)
    return d-(n*d).sum(1,keepdims=True)*n

def make(p,run,out,k,mode,bend):
    m = Model(p,run,k)
    g = m.g
    x = m.bent.copy() if bend else m.shirt.copy()
    v = m.skin(m.pose(bend,0))
    folder = out/f'{k}_{mode}_{bend}'
    folder.mkdir()
    rows = []
    shapes = [x]
    for i in range(1,41):
        pose = m.pose(bend,113*i/40)
        skin = m.skin(pose)
        moved = neighborhood(v,x)(skin)
        moved += offset(m,pose,moved,mode)/40
        x = place(out,g,skin[m.tri].copy(),moved.copy(),True,180)
        v = skin
        shapes.append(x)
        cloth = tree(x,g.tri)
        peak,over,edges = g.limits(x)
        hit = len(tree(skin,m.tri).overlap(cloth))
        fold = len(pairs(cloth,g.tri))
        cuff,side,hem = m.shifts(pose,skin,x)
        row = dict(body=k,mode=mode,bend=bend,index=i,lift=113*i/40,hits=hit,folds=fold,ratio=round(float(peak),6),
                   over=over,edges=edges,wrap=wrapped(g,x,m.joints(pose)),cuff_mm=round(cuff,2),
                   side_mm=round(side,2),hem_mm=round(hem,2))
        rows.append(row)
        if i%5==0:
            print(*row.values(),flush=True)
    np.save(folder/'shapes.npy',np.array(shapes))
    table(folder/'keys.csv',rows)

if __name__=='__main__':
    p,run,out,k,mode,bend=sys.argv[sys.argv.index('--')+1:]
    make(Path(p),Path(run),Path(out),k,mode,int(bend))
