"""Measure tape length around the central connected contour, X left/right."""
import numpy as np

def cross2(a,b):
    return a[0]*b[1]-a[1]*b[0]

def circumference_section(vertices,tri,h):
    # Trace the central contour of the torso by connectivity of cut mesh edges.
    t=tri[(vertices[tri,2].min(1)<h)&(vertices[tri,2].max(1)>=h)]
    edges=np.stack([t,np.roll(t,-1,axis=1)],2).reshape(-1,2)
    p,q=vertices[edges.T]
    cross=(p[:,2]<h)!=(q[:,2]<h)
    p,q=p[cross],q[cross]
    points=p+(q-p)*((h-p[:,2])/(q[:,2]-p[:,2]))[:,None]
    links={}
    for i,pair in enumerate(np.sort(edges[cross],axis=1)):
        links.setdefault(tuple(pair),[]).append(i)
    next_index={}
    for i,j in links.values():
        next_index[i]=j
        next_index[j]=i
    start=int(np.argmin(abs(points[:,0])))
    index=start
    ring=[]
    while True:
        ring.append(points[index,:2])
        index=next_index[index^1]
        if index==start: break
        assert len(ring)<=len(points)
    assert min(p[0] for p in ring)<0<max(p[0] for p in ring)
    # A measuring tape bridges concavities. Compute the 2D convex hull.
    def chain(ordered):
        result=[]
        for p in ordered:
            while len(result)>1 and cross2(result[-1]-result[-2],p-result[-1])<=0:
                result.pop()
            result.append(p)
        return result
    ring.sort(key=tuple)
    hull=np.array(chain(ring)[:-1]+chain(reversed(ring))[:-1])
    return np.linalg.norm(hull-np.roll(hull,1,axis=0),axis=1).sum()
