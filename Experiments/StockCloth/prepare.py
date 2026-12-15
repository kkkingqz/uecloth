"""Bake one Anny animation and transfer the skeleton to the cached panels."""
import csv
import json
import heapq
from pathlib import Path
import sys
import numpy as np
from mathutils.bvhtree import BVHTree

base,out=map(Path,sys.argv[sys.argv.index('--')+1:])
a=np.load(base/'avatar/A.npz')
top=np.load(base/'avatar/topology.npz')
body=a['vertices_cm']
faces=top['faces']
labels=list(top['labels'])
joint=dict(zip(labels,a['bone_heads_cm']))
parents=top['parents']
assert all(i>p for i,p in enumerate(parents))
weights=np.zeros((len(body),len(labels)))
np.add.at(weights,(np.arange(len(body))[:,None],top['indices']),top['weights'])
tree=BVHTree.FromPolygons(body.tolist(),faces.tolist(),all_triangles=True)


def rigid(axis,deg,center):
    x,y,z=axis/np.linalg.norm(axis)
    k=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    w=np.deg2rad(deg)
    r=np.eye(3)+np.sin(w)*k+(1-np.cos(w))*k@k
    m=np.eye(4)
    m[:3,:3]=r
    m[:3,3]=center-r@center
    return m


def trajectory():
    pivot=joint['lowerarm01.L']
    axis=np.cross(pivot-joint['upperarm01.L'],joint['wrist.L']-pivot)
    rows=[]
    poses=[]
    for i in range(721):
        phase='hold'
        angle=lean=turn=shift=0
        for start,n,name in [(300,120,'slow'),(420,30,'fast'),(450,60,'lean'),(510,60,'turn'),(570,60,'walk')]:
            if start<i<=start+n:
                phase=name
                u=(i-start)/n
                h=np.sin(np.pi*u)**2
                if name in ('slow','fast'):angle=68*h
                if name=='lean':lean=22*h
                if name=='turn':turn=30*h
                if name=='walk':shift=30*(1-np.cos(np.pi*u))/2
        if i>630:phase,shift='rest',30
        mats=[]
        for j,name in enumerate(labels):
            m=np.eye(4) if j==0 else mats[parents[j]].copy()
            if j==0:m[0,3]=shift
            if name in ('spine05','spine04','spine03','spine02','spine01'):
                m=m@rigid([1.,0,0],lean/5,joint[name])@rigid([0,0,1.],turn/5,joint[name])
            if name=='lowerarm01.L':m=m@rigid(axis,angle,pivot)
            mats.append(m)
        poses.append(mats)
        rows.append([i,i/60,phase,angle,lean,turn,shift])
    with (out/'scenario.csv').open('w') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['frame','seconds','phase','elbow_delta_deg','lean_deg','turn_deg','x_cm'])
        writer.writerows(rows)
    return np.array(poses,dtype='f')


def pack(w):
    ids=np.argsort(-w,axis=1,kind='stable')[:,:8]
    values=np.take_along_axis(w,ids,axis=1)
    print('discarded max',np.max(1-values.sum(1)))
    return ids,values/values.sum(1,keepdims=True)


def transfer(x):
    result=[]
    for p in x:
        q,_,i,_=tree.find_nearest(tuple(p))
        tri=faces[i]
        u,v=np.linalg.lstsq((body[tri[1:]]-body[tri[0]]).T,np.asarray(q)-body[tri[0]],rcond=None)[0]
        bary=np.maximum([1-u-v,u,v],0)
        result.append(bary@weights[tri]/bary.sum())
    return pack(np.array(result))


def distances(c,idx,pins):
    graph=[{} for _ in range(idx.max()+1)]
    for (u,v),length in zip(idx[c['edge']],c['rest_length_mm']*.1):
        graph[u][v]=graph[v][u]=min(length,graph[u].get(v,np.inf))
    length=np.full(len(graph),np.inf)
    owner=np.full(len(graph),-1)
    queue=[(0,int(i),int(i)) for i in pins]
    heapq.heapify(queue)
    while queue:
        d,i,j=heapq.heappop(queue)
        if length[i]<=d:continue
        length[i],owner[i]=d,j
        for other,l in graph[i].items():
            if d+l<length[other]:heapq.heappush(queue,(d+l,other,j))
    assert np.isfinite(length).all()
    return owner,length


def binary(path,items):
    with path.open('wb') as f:
        for dtype,item in items:
            f.write(np.asarray(item,dtype=dtype).tobytes())


poses=trajectory()
bi,bw=pack(weights)
binary(out/'skeleton.bin',[('i',[len(labels),len(body),len(faces),len(poses)]),('i',parents),
                           ('f',body),('i',faces[:,[0,2,1]]),('i',bi),('f',bw),('f',poses.transpose(0,1,3,2))])
np.savez(out/'skeleton.npz',poses=poses,body=body,faces=faces,bi=bi,bw=bw,labels=labels,heads=a['bone_heads_cm'])
for s in (32,34):
    folder=base/'cache'/str(s)
    c=np.load(folder/'placement.npz')
    meta=json.loads((folder/'index.json').read_text())
    surf=np.load(base/'surfaces'/f'{s}_continuous_120.npz')
    idx=surf['original_to_joined']
    x=surf['vertices_m']*100
    ids,values=transfer(x)
    pins=np.unique(idx[np.concatenate([c['shoulder+'][2:4,0],c['shoulder-'][2:4,0]])])
    assert len(pins)==4
    owner,length=distances(c,idx,pins)
    tri=c['tri']
    seams=np.vstack([c[k] for k in c.files if k.endswith(('+','-'))])
    pieces=[]
    for lo,hi in meta['simulation']['pieces'].values():
        n=((tri>=lo)&(tri<hi)).all(axis=1).sum()
        pieces.append([hi-lo,n])
    assert sum(n for _,n in pieces)==len(tri)
    # Reverse winding for Chaos. X in the pattern is weft, Y is warp.
    binary(out/f'{s}.bin',[('i',[len(idx),len(x),len(tri),len(seams)]),('i',pieces),
           ('f',c['rest_mm']*.1),('f',x),('i',idx),('i',tri[:,[0,2,1]]),('i',seams),
           ('i',ids),('f',values),('i',owner),('f',length)])
    np.savez(out/f'{s}.npz',x=x,idx=idx,tri=idx[tri],panels=tri,uv=c['rest_mm']*.1,
             pins=pins,bones=ids,weights=values,parts=pieces,owner=owner,length=length)
    print(s,pieces,len(x),pins,x[pins],length.max())
