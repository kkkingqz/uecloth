"""Localize first contacts, probe interiors, and compare peak material strain."""
import sys
import csv
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

source,body_dir,report,out,combined=map(Path,sys.argv[sys.argv.index('--')+1:])
body=np.load(body_dir/'body.npy',mmap_mode='r')
sk=np.load(source/'skeleton.npz')
faces=sk['faces'].tolist()
weights=np.array([(i,j,24-i-j) for i in range(25) for j in range(25-i)])/24
edge=weights.min(1)==0
corners=weights.max(1)==1
def sample(points):
    values=[]
    for p in points.reshape(-1,3):
        q,n,_,dist=tree.find_nearest(tuple(p))
        values.append(dist*10*np.sign((p-np.asarray(q))@np.asarray(n)))
    return np.asarray(values).reshape(-1,len(weights))

def add(frame):
    global tree
    x=trace[frame]
    tree=BVHTree.FromPolygons(body[frame].tolist(),faces,all_triangles=True)
    cloth=BVHTree.FromPolygons(x.tolist(),tri.tolist(),all_triangles=True)
    ids=np.unique(np.array([t for _,t in tree.overlap(cloth)],int))
    loc=g['x'][tri[ids]].mean(1)
    wrist=abs(loc[:,0])>41
    depths=sample(weights@x[tri[ids]])
    chains=x[tri[:,1:]]-x[tri[:,0,None]]
    principal=np.linalg.svd(inv@chains,compute_uv=False)[:,0]
    where=g['x'][tri[principal.argmax()]].mean(0)
    def depth(d):return round(float(-d.min(initial=0)),5)
    w.writerow([row['track'],size,mode,frame,len(ids),wrist.sum(),depth(depths[:,corners]),depth(depths[:,edge]),
                depth(depths),depth(depths[wrist]),round(float(principal.max()),5),
                *np.round(where,3),round(float(area[principal>rest_peak].sum()),5),
                round(float(area.sum()),4)])

with open(out/'surface.csv','w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['track','size','mode','frame','faces','wrist_faces','vertex_mm','edge_mm','interior_mm',
                'wrist_mm','peak','peak_x','peak_y','peak_z','area_above_initial_peak_cm2','total_cm2'])
    for row in csv.DictReader(open(report/'sources.csv')):
        if row['track']!='common' and row['mode']!='glide':continue
        size,mode=row['size'],row['mode']
        if row['track']=='paths':
            body=np.load(combined/'body.npy',mmap_mode='r')
        root=source.parent if mode=='stock' else report.parent
        g=np.load(source/(size+'.npz'))
        tri=g['tri']
        uv=g['uv'][g['panels']]
        duv=uv[:,1:]-uv[:,0,None]
        inv=np.linalg.inv(duv)
        area=abs(np.linalg.det(duv))*.5
        trace=np.memmap(root/row['run']/'trace_1.bin',mode='r',dtype='f').reshape(721,-1,3)
        rest_peak=np.linalg.svd(inv@(trace[0][tri[:,1:]]-trace[0][tri[:,0,None]]),compute_uv=False)[:,0].max()
        a=np.genfromtxt(root/row['geometry']/'geometry.csv',delimiter=',',names=True,dtype=None,encoding='utf8')[:721]
        hit=np.flatnonzero(a['body'])
        for i in sorted(set(hit if mode=='glide' else []) | set([0,1,2,hit[0],330,360,435,a['stretch_max'].argmax(),a['hit_cm2'].argmax(),a['local_depth_mm'].argmax()])):
            add(i)
