"""Isolate Blender Cloth coordinate, mass, bending and distributed load effects."""
import csv
import sys
from pathlib import Path
import bpy
import numpy as np

out = Path(sys.argv[-1])
isolate = 'isolate' in sys.argv[sys.argv.index('--')+1:-1]
out.mkdir(exist_ok=False, parents=True)
frames = 120
x, y = np.meshgrid(np.arange(6), np.arange(13))
x, y = x.ravel()*.018, y.ravel()*.018
faces = []
for j in range(12):
    for i in range(5):
        a = j*6+i
        faces.extend([(a,a+1,a+7),(a,a+7,a+6)])


def coupon(case, test='bend', offset=0, scale=1, k=3., bending=.015,
           density=.17, model='ANGULAR', flip=False, air=1.):
    mesh = bpy.data.meshes.new(case)
    if test=='stretch':
        p = np.c_[x+offset, np.zeros_like(x), -y]
    else:
        p = np.c_[x+offset, y, np.zeros_like(x)]
    mesh.from_pydata(p.tolist(), [], [t[::-1] for t in faces] if flip else faces)
    mesh.update()
    obj = bpy.data.objects.new(case,mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new('Cloth','CLOTH')
    s = mod.settings
    s.mass = scale*density*.09*.216/len(p)
    s.quality = 8
    s.time_scale = .15
    s.bending_model = model
    s.tension_stiffness = s.compression_stiffness = k
    s.shear_stiffness = k/3
    s.bending_stiffness = bending
    s.air_damping = air
    mod.collision_settings.use_collision = False
    fixed = dict(bend=12,stretch=6,free=0)[test]
    if fixed:
        group = obj.vertex_groups.new(name='clamp')
        group.add(list(range(fixed)),1,'REPLACE')
        s.vertex_group_mass = group.name
    return dict(obj=obj,p=p,case=case,test=test,mass=s.mass,scale=scale,k=k,
                bending=bending,model=model,offset=offset,flip=flip,free=len(p)-fixed)


def flex_controls():
    controls = []
    for x0 in [0,3,8]:
        for variant in ['ref','no_damping','no_stiffness','neither','substeps','heavy']:
            item=coupon(f'{variant}_{x0}',offset=x0,scale=1000 if variant=='heavy' else 1,
                        bending=0 if variant in ('no_stiffness','neither') else .015)
            s=item['obj'].modifiers[0].settings
            if variant in ('no_damping','neither'):
                s.bending_damping=0
            if variant=='substeps':
                s.quality=16
            controls.append(item)
    return controls


def sample(g, writer):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 60
    scene.gravity = (0,0,-g)
    assert abs(scene.gravity.z+g)<1e-4
    tests = []
    if isolate:
        tests=flex_controls()
    elif abs(g)<=9.81:
        for scale in [1,1000]:
            for offset in [0,3,8]:
                tests.append(coupon(f'knit_{offset}_{scale}',offset=offset,scale=scale))
            tests.append(coupon(f'reversed_{scale}',offset=3,scale=scale,flip=True))
            tests.append(coupon(f'linear_{scale}',offset=3,scale=scale,model='LINEAR'))
            tests.append(coupon(f'woven_{scale}',offset=8,scale=scale,k=15,
                                density=.13,bending=.05))
            tests.append(coupon(f'free_{scale}',test='free',scale=scale,air=0.))
    if g>=0 and not isolate:
        for scale in [1,1000]:
            for k in [3,15]:
                tests.append(coupon(f'pull_{k}_{scale}',test='stretch',scale=scale,k=k))
    for frame in range(1,frames+1):
        scene.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        for t in tests:
            q = np.empty(t['p'].shape,'f')
            t['obj'].evaluated_get(dg).data.vertices.foreach_get('co',q.ravel())
            if frame==1:
                np.testing.assert_allclose(q,t['p'],atol=1.e-6)
                t['first']=q.astype(float)
            if t.get('failed'):
                continue
            if not np.isfinite(q).all() or abs(q).max()>20:
                print('Stopped',g,t['case'],frame,'non-finite or outside 20 m',flush=True)
                t['failed']=True
                mod=t['obj'].modifiers[0]
                mod.show_viewport=False
                continue
            tip = (t['first']-q)[-6:,2].mean()*1000
            # Force in solver units. See SIM_mass_spring.cc in Blender 5.3.
            force = t['free']*t['mass']*.001*g
            writer.writerow([g,frame,t['case'],t['test'],t['offset'],t['scale'],t['k'],
                             t['bending'],t['model'],int(t['flip']),t['mass'],force,tip])
    print('Completed',g,len(tests),flush=True)


with (out/'samples.csv').open('w') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['scene_g','frame','case','test','offset_m','mass_factor','k','bending',
                     'model','flipped','vertex_mass','force_solver','drop_mm'])
    for gravity in ([9.81,.00981] if isolate else [0,9.81,-9.81,49.05,98.1]):
        sample(gravity,writer)
