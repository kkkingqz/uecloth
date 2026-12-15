"""Blender Cloth, same stage-one panels, seam springs, material and starting state."""
import bpy
import sys
import time
import json
import csv
import numpy as np
from pathlib import Path
from mathutils.bvhtree import BVHTree

base,source,body_dir,out=map(Path,sys.argv[sys.argv.index('--')+1:][:4])
size,rate=sys.argv[-2:]
spec=base/'cache'/size
meta=json.loads((spec/'index.json').read_text())
data=np.load(spec/'placement.npz')
g=np.load(source/(size+'.npz'))
sk=np.load(source/'skeleton.npz')
trajectory=np.load(body_dir/'body.npy',mmap_mode='r')
faces=sk['faces'].tolist()
assert np.allclose(data['rest_mm']*.1,g['uv']) and np.array_equal(g['panels'],data['tri'])
idx=g['idx']
initial=data['positions_m']
seams=np.vstack([data[k] for k in data.files if k.endswith(('+','-'))])
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.render.fps=60
scene.frame_end=451
scene.gravity=(0,0,-9.81)
def mesh(name,x,tri,edges=()):
    m=bpy.data.meshes.new(name)
    m.from_pydata(x.tolist(),list(edges),tri)
    m.update()
    obj=bpy.data.objects.new(name,m)
    bpy.context.collection.objects.link(obj)
    return obj

avatar=mesh('Anny',trajectory[0]*.01,faces)
avatar.modifiers.new('Body','COLLISION')
avatar.collision.thickness_outer=avatar.collision.thickness_inner=.002
shirt=mesh('Teagan',initial,g['panels'].tolist(),seams.tolist())
shirt.shape_key_add(name='Basis')
key=shirt.shape_key_add(name='Rest2D')
flat=np.c_[g['uv']*.01,np.zeros(len(idx))]
for j,(l,h) in enumerate(meta['simulation']['pieces'].values()):
    flat[l:h,0]+=j*.75
key.data.foreach_set('co',flat.astype('f').ravel())
key.value=0
shirt.active_shape_key_index=0
shirt.modifiers.new('Keep rest data','WELD').merge_threshold=1e-9
cloth=shirt.modifiers.new('Blender Cloth','CLOTH')
s=cloth.settings
s.rest_shape_key=key
s.use_sewing_springs=True
s.sewing_force_max=0
s.quality=8
s.time_scale=float(rate)
s.bending_model='ANGULAR'
s.mass=meta['simulation']['mass_setting']
s.tension_stiffness=s.compression_stiffness=3
s.shear_stiffness=1
s.bending_stiffness=.015
s.air_damping=1
cs=cloth.collision_settings
cs.distance_min=cs.self_distance_min=.002
cs.collision_quality=4
cs.use_collision=cs.use_self_collision=True
cloth.point_cache.frame_end=451
print(meta['material'],s.mass,s.time_scale,bpy.app.version_string,flush=True)

def animate(sc):
    pos=(trajectory[sc.frame_current-1]*.01).astype('f')
    avatar.data.vertices.foreach_set('co',pos.ravel())
    avatar.data.update()

bpy.app.handlers.frame_change_pre.append(animate)
def read(obj,expected):
    assert len(obj.data.vertices)==len(expected)
    v=np.empty_like(expected,dtype='f')
    obj.data.vertices.foreach_get('co',v.ravel())
    assert np.isfinite(v).all()
    return v*100

start=time.monotonic()
with (out/'trace_1.bin').open('wb') as trace,(out/'check.csv').open('w') as fd:
    writer=csv.writer(fd,lineterminator='\n')
    writer.writerow(['frame','elapsed_s','avatar_error_mm','hit_pairs','self_pairs','gap_max_mm'])
    tri=g['tri'].tolist()
    for i in range(451):
        scene.frame_set(i+1)
        dg=bpy.context.evaluated_depsgraph_get()
        body=read(avatar.evaluated_get(dg),trajectory[i])
        error=abs(body-trajectory[i]).max()*10
        assert np.allclose(body,trajectory[i],atol=2e-5)
        y=read(shirt.evaluated_get(dg),initial)
        x=np.zeros_like(g['x'])
        np.add.at(x,idx,y)
        x/=np.bincount(idx)[:,None]
        if not i:assert np.allclose(x,g['x'],atol=2e-5)
        x.astype('f').tofile(trace)
        t=BVHTree.FromPolygons(x.tolist(),tri,all_triangles=True)
        hits=t.overlap(BVHTree.FromPolygons(body.tolist(),faces,all_triangles=True))
        crossed=sum(1 for u,v in t.overlap(t) if u<v and not set(tri[u])&set(tri[v]))
        gap=np.linalg.norm(y[seams[:,0]]-y[seams[:,1]],axis=1).max()*10
        writer.writerow([i,time.monotonic()-start,error,len(hits),crossed,gap])
        if i%30==0:
            fd.flush()
            print(i,len(hits),crossed,gap,flush=True)
