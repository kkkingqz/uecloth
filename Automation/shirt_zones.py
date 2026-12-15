"""Partition garment edges by distance to the neckline and panel membership."""
from heapq import heappush,heappop
import numpy as np

def regions(p):
    g=np.load(p/'shirt.npz')
    with (p/'fit.bin').open('rb') as stream:
        n,count=np.fromfile(stream,'<i4',2)
        stream.seek(12*n,1)
        e=np.fromfile(stream,[('a','<i4'),('b','<i4'),('cap','<f4')])
    assert count==len(e)
    adj=[[] for _ in range(n)]
    rest=g['rest']
    a,b=e['a'],e['b']
    for i,j,d in zip(a,b,np.linalg.norm(rest[a]-rest[b],axis=1)):
        adj[i].append((j,d))
        adj[j].append((i,d))
    dist=np.full(n,np.inf)
    heap=[]
    for panel in ['front','back']:
        for i in g['weld'][g[panel][-1,9:24]]:
            dist[i]=0
            heappush(heap,(0,i))
    while heap:
        d,i=heappop(heap)
        if d>dist[i]:continue
        for j,w in adj[i]:
            if d+float(w)<dist[j]:
                dist[j]=d+float(w)
                heappush(heap,(dist[j],j))
    assert np.isfinite(dist).all()
    near=(dist[a]+dist[b])*.5<=5
    sleeve=np.zeros(n,dtype=bool)
    for panel in g['pieces']:
        if '_' in panel:sleeve[g['weld'][g[panel]]]=True
    arm=sleeve[a]&sleeve[b]&~near
    return e,dict(neck=near,sleeves=arm,torso=~(near|arm))
