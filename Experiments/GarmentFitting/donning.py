"""Geometric tests only. A local opening test is not a full dressing simulation."""
import csv
import json
from pathlib import Path
import sys
import numpy as np
from mathutils.bvhtree import BVHTree

source,study,out=map(Path,sys.argv[sys.argv.index('--')+1:])
top=np.load(source/'topology.npz')
avatar=np.load(source/'A.npz')
v=avatar['vertices_cm']*10
f=top['faces']
joints=dict(zip(top['labels'],avatar['bone_heads_cm']*10))
dims={s:json.loads((study/f'{s}_continuous_1/input.json').read_text())['dims_mm'] for s in (30,32,34)}


def unit(a):
    return a/np.linalg.norm(a)


def tree(vertices,tri):
    return BVHTree.FromPolygons(vertices.tolist(),tri.tolist(),all_triangles=True)


def table(name,rows):
    with (out/name).open('w') as fd:
        w=csv.DictWriter(fd,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def hand(side,amount,thumb=None):
    # No rescaling. Rotate bone groups towards the long axis of the palm,
    # using the original skinning weights. Reject poses with face crossings.
    end='.'+side
    wrist=joints['wrist'+end]
    axis=unit(joints['finger3-1'+end]-wrist)
    vertices=v.copy()
    for finger in range(1,6):
        name='finger'+str(finger)+'-'
        base=joints[name+'1'+end]
        target=unit(joints[name+'3'+end]-base)
        rot=unit(np.cross(target,axis))
        # Thumb adduction begins at its base. Leave the wrist unchanged.
        angle=(thumb if thumb is not None and finger==1 else amount)*np.arccos(np.clip(target@axis,-1,1))
        weights=np.array([k.startswith(name) and k.endswith(end) for k in top['labels']])
        w=(weights[top['indices']]*top['weights']).sum(axis=1)
        u=v-base
        delta=(np.cos(angle)-1)*(u-(u@rot)[:,None]*rot)+np.sin(angle)*np.cross(rot,u)
        vertices+=w[:,None]*delta
    tri=f[((1 if side=='L' else -1)*v[f,0]>350).all(axis=1)]
    bvh=tree(vertices,tri)
    intersections=sum(1 for i,j in bvh.overlap(bvh) if i<j and not set(tri[i])&set(tri[j]))
    return vertices,tri,wrist,axis,intersections


def sweep(name,xyz,faces,origin,axis,start,opening,collisions=0):
    # Intersect each slab with all triangles. Use its projected convex envelope
    # and 2 mm clearance to bound every intermediate section of the slab.
    e1=unit(np.cross(axis,[1,0,0]))
    basis=np.stack([np.cross(e1,axis),e1,axis])
    p=(xyz-origin)@basis.T
    angles=np.arange(96)*2*np.pi/96
    normals=np.c_[np.cos(angles),np.sin(angles)]
    edges=np.unique(np.sort(np.concatenate([faces[:,[j,j-1]] for j in range(3)]),axis=1),axis=0)
    u,w=p[edges.T]
    verts=p[np.unique(faces)]
    z=np.arange(start,verts[:,2].max()+2,2.)
    def section(level):
        use=(u[:,2]<level)!=(w[:,2]<level)
        a,b=u[use],w[use]
        return (a+(b-a)*((level-a[:,2])/(b[:,2]-a[:,2]))[:,None])[:,:2]
    prev=section(z[0])
    supports=[]
    for lo,hi in zip(z,z[1:]):
        sec=section(hi)
        inner=verts[(verts[:,2]>=lo)&(verts[:,2]<=hi),:2]
        cloud=np.vstack([prev,inner,sec])
        assert len(cloud)>0
        supports.append((cloud@normals.T).max(0)+2.)
        prev=sec
    supports=np.array(supports)
    # Enclose both neighbouring slabs at each node. Interpolation between
    # support polygons remains an outer bound throughout the intervening slab.
    h=np.vstack([supports[0],np.maximum(supports[1:],supports[:-1]),supports[-1]])
    inv=np.linalg.inv(np.stack([normals,np.roll(normals,-1,axis=0)],axis=1))
    pts=np.einsum('ijk,nik->nij',inv,np.stack([h,np.roll(h,-1,axis=1)],axis=2))
    assert np.max(pts@normals.T-h[:,None,:])<1e-5
    lengths=np.linalg.norm(pts-np.roll(pts,1,axis=1),axis=2).sum(1)
    # Add the clear plane just beyond the tip to make the outside start explicit.
    points=np.concatenate([pts,np.broadcast_to(z[:,None,None],(*pts.shape[:2],1))],axis=2)
    world=points@basis+origin
    np.savez_compressed(out/(name+'.npz'),path_mm=world[::-1],distance_mm=z[::-1],
                        lengths_mm=lengths[::-1])
    record=dict(path=name,opening=opening,pose_crossings=collisions,
                peak_plane_mm=round(float(z[lengths.argmax()]),1),
                largest_loop_mm=round(float(lengths.max()),2))
    for s,info in dims.items():
        record['extension_pct_'+str(s)]=round(100*(float(lengths.max())/info[opening]-1),2)
    return record


local=[]
for tilt in (0,15,-15):
    a=np.deg2rad(tilt)
    local.append(sweep('head_'+str(tilt),v,f,np.array([0.,-29.,640.]),
                       np.array([0.,np.sin(a),np.cos(a)]),0,'neck'))
for side in ['L','R']:
    for amount in [0,.25,.30,.35,.40,.45,.50,.75]:
        vertices,tri,origin,axis,cross=hand(side,amount)
        rec=sweep('hand_'+side+'_'+str(amount),vertices,tri,origin,axis,0,'wrist',cross)
        local.append(rec)
    for thumb in [.35,.45,.55,.65,.75,1.]:
        vertices,tri,origin,axis,cross=hand(side,.25,thumb)
        local.append(sweep('thumb_'+side+'_'+str(thumb),vertices,tri,origin,axis,0,'wrist',cross))
table('openings.csv',local)


def full(s):
    directory=study/f'{s}_continuous_1'
    cut=np.load(directory/'cut.npz')
    p=np.load(directory/'motion_m.npy',mmap_mode='r')[-1].astype(float)*1000
    ids=np.arange(len(p))
    for key in cut.files:
        if key.endswith(('+','-')):
            for l,r in cut[key]:
                ids[ids==ids[r]]=ids[l]
    _,index,count=np.unique(ids,return_inverse=True,return_counts=True)
    vjoin=np.stack([np.bincount(index,weights=q)/count for q in p.T],axis=1)
    tri=index[cut['tri']]
    # Negative control. Rigid translation over the entire static A pose,
    # beginning strictly above the top of the head.
    high=10*np.ceil((v[:,2].max()-vjoin[:,2].min()+20)/10)
    for dz in np.arange(high,-1,-10):
        cloth=tree(vjoin+[0,0,dz],tri)
        hits=body.overlap(cloth)
        yield dict(size=s,dz_mm=int(dz),pairs=len(hits))


body=tree(v,f)
table('straight.csv',[row for s in dims for row in full(s)])
