"""Dimension groups in mm. Body descriptors use no fitted garment."""
import json
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

lab=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(lab/'Reserve'),str(lab/'GarmentTransfer'),str(lab/'PatternResource')]
from sections import chain
from study import CODES, save
from fit_inputs import norm
NAMES=['S','B','T','Mid','Wide','Deep']


def profile(name,matrix,direct):
    with np.load((matrix if name in NAMES[:3] else direct)/name/'rig.npz') as data:
        if name not in NAMES[:3]:
            assert str(data['profile'])==name
        return dict(data)


def body_row(name,r):
    v=r['vertices_cm'].astype(float)*10
    f=r['faces']
    j=dict(zip(r['labels'],r['bone_heads_cm']*10))
    p={k:float(r[k+'_z'])*10 for k in ['bust','waist','hips']}
    row={'body':name,'height':np.ptp(v[:,2])}
    points={}
    for tag,z in p.items():
        poly,stats=chain(v,f,np.array([0.,j['pelvis.L'][1],z]),np.array([0.,0.,1.]))
        loop=poly['xyz']
        points[tag]=loop
        row[tag]=stats['hull_mm']
        row[tag+'_path']=stats['length_mm']
        row[tag+'_width'],row[tag+'_depth']=np.ptp(loop[:,:2],axis=0)
    row['waist_z']=p['waist']
    row['rise']=p['waist']-p['hips']
    row['waist_bust']=p['bust']-p['waist']
    row['shoulders']=norm(j['upperarm01.L']-j['upperarm01.R'])
    row['torso']=.5*(j['upperarm01.L'][2]+j['upperarm01.R'][2])-p['waist']
    # Intrinsic diagonals, using the same anatomical definitions on all rigs.
    edges=np.unique(np.sort(np.stack([f,np.roll(f,1,1)],axis=2).reshape(-1,2)),axis=0)
    graph=csr_matrix((norm(v[edges[:,1]]-v[edges[:,0]]),edges.T),shape=(len(v),len(v)))
    tree=cKDTree(v)
    for side,sign in [('L',1),('R',-1)]:
        a=j['upperarm01.'+side]
        axis=j['lowerarm01.'+side]-a
        origin=a+.25*axis
        loop,stats=chain(v,f,origin,axis/norm(axis))
        # Plane must isolate the arm rather than returning a torso contour.
        assert (loop['xyz'][:,0]*sign>0).all(), name
        row['prox_arm_'+side]=stats['hull_mm']
        row['neck_arm_'+side]=norm(a-j['neck01'])
        # Top of shoulder and contralateral lateral waist. Use the shorter surface route.
        d=np.hypot(v[:,0]-a[0],v[:,1]-a[1])
        fixed=np.flatnonzero((d<20)&(v[:,2]>a[2]))
        start=fixed[np.argmax(v[fixed,2])]
        waist=points['waist']
        opposite=tree.query(waist[np.argmin(waist[:,0]*sign)])[1]
        row['diag_'+side]=dijkstra(graph,directed=False,indices=start)[opposite]
        row['shoulder_waist_'+side]=v[start,2]-p['waist']
    for tag in ('prox_arm','neck_arm','diag','shoulder_waist'):
        row[tag]=(row[tag+'_L']+row[tag+'_R'])/2
    return row


def sew_paths(g,info):
    c=info['contours']
    def group(*edges):
        return [np.array(c[x]) for x in edges]
    paths={}
    if 'front_L.inseam' in c:
        paths['belt']=group('waistband.top')
        for side in ('L','R'):
            for seam in ('side','inseam'):
                paths[seam+'_'+side]=group('front_'+side+'.'+seam)
        paths['cf']=group('front_L.cf')
        paths['cb']=group('back_L.cb')
        return paths
    if 'front.shoulder_L' in c:
        paths['shoulder_L']=group('front.shoulder_L')
        paths['shoulder_R']=group('front.shoulder_R')
        for side in ('L','R'):
            back='back_'+side+'.armhole' if 'back_'+side+'.armhole' in c else 'back.armhole_'+side
            paths['armhole_'+side]=group('front.armhole_'+side,back)
        if 'underband.bottom' in c:
            paths['underband']=group('underband.bottom')
    else:
        paths['belt']=group('waistband.top')
    paths['side_L']=group('front.side_L')
    paths['side_R']=group('front.side_R')
    pts=g['uv']
    front=g['panel']=='front'
    panel=g['tri'][front[g['tri'][:,0]]]
    e=np.unique(np.sort(np.stack([panel,np.roll(panel,1,1)],axis=2).reshape(-1,2)),axis=0)
    graph=csr_matrix((norm(pts[e[:,1]]-pts[e[:,0]]),e.T),shape=(len(pts),len(pts)))
    for side,other in [('L','R'),('R','L')]:
        if 'front.shoulder_L' in c:
            start=c['front.armhole_'+side][0 if side=='L' else -1]
            end=c['front.side_'+other][-1 if side=='L' else 0]
        else:
            start=c['front.side_'+side][0 if side=='L' else -1]
            end=c['front.side_'+other][0 if side=='L' else -1]
        _,pred=dijkstra(graph,directed=False,indices=start,return_predecessors=True)
        path=[end]
        while path[-1]!=start:
            assert pred[path[-1]]>=0
            path.append(pred[path[-1]])
        paths['front_diagonal_'+side]=[np.array(path)]
    return paths


def contour_lengths(paths,coords):
    return {name:sum(norm(np.diff(coords[ids],axis=0)).sum() for ids in segments)
            for name,segments in paths.items()}


def item(folder,code):
    root=folder/code
    with np.load(root/'pattern.npz') as data:
        g=dict(data)
    info=json.loads((root/'pattern.json').read_text())
    return g,info


if __name__=='__main__':
    matrix,direct,patterns,out=map(Path,sys.argv[1:])
    rows=[body_row(k,profile(k,matrix,direct)) for k in NAMES]
    save(out/'bodies.csv',rows)
    flat=[]
    for code in CODES:
        g,info=item(patterns,code)
        for name,length in contour_lengths(sew_paths(g,info),g['uv']).items():
            flat.append(dict(code=code,feature=name,mm=length))
    save(out/'paths.csv',flat)
