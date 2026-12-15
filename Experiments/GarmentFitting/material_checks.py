"""Compare the two numerical cloth recipes, with the same nominal force per strip."""
import sys
import csv
from pathlib import Path
import bpy
import numpy as np

out=Path(sys.argv[-1])
names=['material','test','direction','g','frame','vertices','area_m2','density_g_m2',
       'mass_g','mass_param','force_solver','change_mm','normal_gap_mm','status']
recipes={'jersey':(.17,3,.015),'shirting':(.13,15,.05)}
down=np.array([0,np.cos(np.deg2rad(20)),-np.sin(np.deg2rad(20))])
normal=np.array([0,-down[2],down[1]])


def mesh(name,p,f):
    m=bpy.data.meshes.new(name)
    m.from_pydata(p.tolist(),[],f)
    m.update()
    obj=bpy.data.objects.new(name,m)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def patch(recipe,test,direction,index,load):
    density,k,bend=recipes[recipe]
    # Direction describes the mesh axes of this isotropic proxy. A 45 degree
    # mesh has alternating half-pitch offsets and clipped side triangles.
    rows=6 if test=='bend' else 12
    cols=5
    pitch=.018
    points=[]
    faces=[]
    if direction==45:
        # Rectangular boundary remains 90 x 216. Interior diagonals run at ±45°.
        for j in range(rows+1):
            for i in range(cols+1):
                points.append((i*pitch,j*pitch))
        for j in range(rows):
            for i in range(cols):
                a=j*(cols+1)+i
                b,c,d=a+1,a+cols+2,a+cols+1
                e=len(points)
                points.append(((i+.5)*pitch,(j+.5)*pitch))
                faces.extend([(a,b,e),(b,c,e),(c,d,e),(d,a,e)])
    else:
        nx,ny=(rows,cols) if direction==90 else (cols,rows)
        for j in range(ny+1):
            for i in range(nx+1):
                points.append(((cols-j)*pitch,i*pitch) if direction==90 else (i*pitch,j*pitch))
        for j in range(ny):
            for i in range(nx):
                a=j*(nx+1)+i
                faces.extend([(a,a+1,a+nx+2),(a,a+nx+2,a+nx+1)])
    uv=np.array(points)
    t=uv[np.array(faces)]
    area=abs(np.linalg.det(t[:,1:]-t[:,:1])).sum()*.5
    assert abs(area-rows*cols*pitch**2)<1e-10
    u,v=uv.T
    last=np.flatnonzero(v==v.max())
    origin=np.array([index*.35,0,0])
    if test=='stretch':
        p=origin+np.c_[u,0*u,-v]
        fixed=np.flatnonzero(v==0)
    elif test=='bend':
        p=origin+np.c_[u,v,0*u]
        fixed=np.flatnonzero(v<=pitch)
    else:
        fixed=[]
        p=origin+u[:,None]*[1,0,0]+v[:,None]*down+.0045*normal
        corners=np.array([[-.1,-.2],[.2,-.2],[.2,2.5],[-.1,2.5]])
        base=origin+corners[:,:1]*[1,0,0]+corners[:,1:]*down
        surf=mesh('slope',base,[(0,1,2,3)])
        surf.modifiers.new('plane','COLLISION')
        surf.collision.thickness_outer=.002
        surf.collision.cloth_friction=5 if test=='slide' else 0
    obj=mesh(test,p,faces)
    mod=obj.modifiers.new('cloth','CLOTH')
    s=mod.settings
    s.mass=1000*density*area/len(p)
    s.quality=8
    s.time_scale=.15
    s.tension_stiffness=s.compression_stiffness=k
    s.shear_stiffness=k/3
    s.bending_stiffness=bend
    s.air_damping=1
    mod.collision_settings.use_collision=not len(fixed)
    mod.collision_settings.distance_min=.002
    mod.collision_settings.collision_quality=4
    if len(fixed):
        group=obj.vertex_groups.new(name='fixed')
        group.add(list(map(int,fixed)),1,'REPLACE')
        s.vertex_group_mass=group.name
    free_mass=(len(p)-len(fixed))*s.mass
    g=9.81
    if test=='stretch':
        # Keep global gravity within Blender's range. Attenuate per coupon.
        g=load/(free_mass*.001)
        s.effector_weights.gravity=g/180
        assert abs(180*s.effector_weights.gravity-g)<.001
    row=[recipe,test,direction,g,0,len(p),area,density*1000,density*area*1000,s.mass,
         .001*free_mass*g]
    return obj,p,last,row


def series(load,writer):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.gravity=(0,0,-180 if load else -9.81)
    scene.render.fps=60
    tests=[]
    for name in recipes:
        cases=[('stretch',x) for x in (0,90,45)] if load else [('bend',0),('bend',90),('slide',0),('slide_free',0)]
        for test,direction in cases:
            tests.append(patch(name,test,direction,len(tests),load))
    for frame in range(1,121):
        scene.frame_set(frame)
        dg=bpy.context.evaluated_depsgraph_get()
        for obj,p,last,row in tests:
            q=np.empty(p.shape,'f')
            obj.evaluated_get(dg).data.vertices.foreach_get('co',q.ravel())
            assert np.isfinite(q).all()
            if frame==1:
                np.testing.assert_allclose(q,p,atol=1e-6)
            if frame not in (1,10,30,60,90,120):
                continue
            row[4]=frame
            gap=''
            if row[1].startswith('slide'):
                change=(q-p).mean(0)@down
                gap=1000*(.0045+(q-p).mean(0)@normal)
            else:
                change=(p-q)[last,2].mean()
            writer.writerow([*row,change*1000,gap,'ok'])


with (out/'coupons.csv').open('w') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(names)
    for load in (0,.03,.15,.30):
        series(load,writer)
