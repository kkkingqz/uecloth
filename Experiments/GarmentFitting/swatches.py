"""Numerical coupon responses, not measurements of real fabric. Run in Blender."""
import csv
import sys
from pathlib import Path
import bpy
import numpy as np

out=Path(sys.argv[-1])
out.mkdir(parents=True,exist_ok=False)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.render.fps=60
scene.gravity=(0,0,-9.81)
tests=[]


def mesh(name,p,f):
    m=bpy.data.meshes.new(name)
    m.from_pydata(p.tolist(),[],f)
    m.update()
    obj=bpy.data.objects.new(name,m)
    scene.collection.objects.link(obj)
    return obj


def patch(name,test,density,stiffness,bending):
    # 90 x 216 mm rectangle, same area in all runs. The bias mesh uses
    # diamonds formed by connecting cell centres to the corners.
    x,y=np.meshgrid(np.arange(6),np.arange(13))
    uv=list(zip(x.ravel(),y.ravel()))
    faces=[]
    for j in range(12):
        for i in range(5):
            a=j*6+i
            b,c,d=a+1,a+7,a+6
            if test=='bias':
                k=len(uv)
                uv.append((i+.5,j+.5))
                faces.extend([(a,b,k),(b,c,k),(c,d,k),(d,a,k)])
            elif test=='weft':
                faces.extend([(a,b,d),(b,c,d)])
            else:
                faces.extend([(a,b,c),(a,c,d)])
    v=np.array(uv)*.018
    x,y=v.T
    origin=np.array([len(tests)*1.,0,0])
    if test=='slide':
        angle=np.deg2rad(20)
        down=[0,np.cos(angle),-np.sin(angle)]
        up=[0,np.sin(angle),np.cos(angle)]
        plane=np.array([[-.4,-.5],[.4,-.5],[.4,2.5],[-.4,2.5]])
        base=origin+plane[:,:1]*[1,0,0]+plane[:,1:]*down
        surf=mesh(name+' plane',base,[(0,1,2,3)])
        surf.modifiers.new('plane','COLLISION')
        surf.collision.thickness_outer=.002
        surf.collision.cloth_friction=5
        p=origin+v[:,:1]*[1,0,0]+v[:,1:]*down+.0045*np.array(up)
    elif test=='bend':
        p=origin+np.c_[x,y,np.zeros_like(y)]
    else:
        p=origin+np.c_[x,np.zeros_like(y),-y]
    obj=mesh(name+test,p,faces)
    mod=obj.modifiers.new('test','CLOTH')
    s=mod.settings
    s.mass=density*.09*.216/len(p)
    s.quality=8
    s.time_scale=.15
    s.tension_stiffness=s.compression_stiffness=stiffness
    s.shear_stiffness=stiffness/3
    s.bending_stiffness=bending
    s.air_damping=1
    mod.collision_settings.distance_min=.002
    mod.collision_settings.collision_quality=4
    if test!='slide':
        group=obj.vertex_groups.new(name='fixed')
        group.add(list(range(12 if test=='bend' else 6)),1,'REPLACE')
        s.vertex_group_mass=group.name
    tests.append((name,test,obj,p,density,stiffness,bending))


for cloth,density,k,b in [('knit_proxy',.17,3,.015),('woven_proxy',.13,15,.05)]:
    for test in ('warp','weft','bias','bend','slide'):
        patch(cloth,test,density,k,b)

with (out/'swatches.csv').open('w') as f:
    writer=csv.writer(f)
    writer.writerow(['frame','model','test','density_g_m2','k','bend','change_mm'])
    for frame in range(1,121):
        scene.frame_set(frame)
        if frame not in [1,10,30,60,90,120]:
            continue
        dg=bpy.context.evaluated_depsgraph_get()
        for name,test,obj,p,density,k,b in tests:
            q=np.empty(p.shape,'f')
            obj.evaluated_get(dg).data.vertices.foreach_get('co',q.ravel())
            if frame==1:
                np.testing.assert_allclose(q,p,atol=1e-6)
            if test=='slide':
                delta=(q-p).mean(0)@[0,np.cos(np.deg2rad(20)),-np.sin(np.deg2rad(20))]
            else:
                delta=(p-q)[72:78,2].mean()
            assert np.isfinite(delta)
            writer.writerow([frame,name,test,density*1000,k,b,round(delta*1000,5)])
