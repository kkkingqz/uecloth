"""B01 and B03 replays on Newton VBD. SI inside, cm float32 for tube-check."""
import json,hashlib,sys
from pathlib import Path
import numpy as np
import newton as nt
import warp as wp

def poses(x,tri):
    p,q,r=x[tri].astype(float).transpose(1,0,2)
    a,b=q-p,r-p
    h=np.linalg.norm(a,axis=1)
    k=(a*b).sum(1)/h
    w=np.linalg.norm(np.cross(a,b),axis=1)/h
    return np.linalg.inv(np.stack((h,k,0*h,w),axis=1).reshape(-1,2,2))

def run(src,out,name):
    info=json.loads((src/'manifest.json').read_text())[name]
    path=src/info['file']
    assert hashlib.sha256(path.read_bytes()).hexdigest()==info['sha256']
    data=np.load(path)
    body,cloth,target=[data[key] for key in ('body_m','cloth_m','rest_m')]
    moving=body.ndim==3
    if moving:
        motion=body
        body=motion[0]
        pinned=data['pinned']+len(body)
        assert len(pinned)==24 and np.array_equal(pinned,np.arange(len(body),len(body)+24))
        np.testing.assert_allclose(cloth[:24],target[:24],atol=1.e-6)
    scene=nt.ModelBuilder(gravity=tuple(info['gravity_m_s2']))
    for points,indices in ((body,data['body_tri']),(cloth,data['cloth_tri'])):
        scene.add_cloth_mesh(pos=wp.vec3(0.),rot=wp.quat_identity(),scale=1.,
            vertices=[wp.vec3(v) for v in points],indices=indices.ravel().astype(np.int32),
            vel=wp.vec3(0.),density=info.get('density_kg_m2',.35),tri_ke=1000.,tri_ka=1000.,tri_kd=.0002,
            edge_ke=.0001,edge_kd=.0001)
    scene.color()
    model=scene.finalize(device='cpu')
    model.soft_contact_mu=info['friction']
    model.soft_contact_ke=1000.
    model.soft_contact_kd=.1
    model.particle_flags.numpy()[:len(body)] |= int(nt.ParticleFlags.KINEMATIC)
    if moving:
        model.particle_flags.numpy()[pinned] |= int(nt.ParticleFlags.KINEMATIC)
    solver=nt.solvers.SolverVBD(model,iterations=10,particle_enable_self_contact=True,
        particle_self_contact_margin=info['contact_m'],particle_self_contact_gap=.002,
        particle_enable_tile_solve=False)
    x,y=model.state(),model.state()
    ctrl=model.control()
    pipeline=nt.CollisionPipeline(model)
    contacts=pipeline.contacts()
    matrices=model.tri_poses.numpy()[len(data['body_tri']):]
    tri=data['cloth_tri']
    np.testing.assert_allclose(matrices,poses(cloth,tri),atol=.001,rtol=1e-5)
    dt=info['dt_s']
    ramp=round(info['ramp_rest_s']/dt)
    with (out/(name+'.raw')).open('wb') as f:
        steps=3*ramp
        if moving:
            sub=round(info['pose_step_s']/dt)
            steps=sub*(len(motion)-1)
            (x.particle_q.numpy()*100).astype('<f4').tofile(f)
            gravity=np.array(info['gravity_m_s2'])
            print('steps',steps,'gravity',model.gravity.numpy(),flush=True)
        for step in range(1,steps+1):
            if moving:
                j=(step-1)//sub
                body=motion[j]+(motion[j+1]-motion[j])*((step-j*sub)/sub)
                ctrl.particle_target_q.numpy()[:len(body)]=body
                model.gravity.numpy()[:]=gravity*min(1,step*dt/info['ramp_gravity_s'])
            if step<=ramp:
                matrices[:]=poses(cloth+(target-cloth)*(step/ramp),tri)
            x.clear_forces()
            if step%40==1: solver.rebuild_bvh(x)
            solver.step(x,y,ctrl,contacts,dt)
            x,y=y,x
            pts=x.particle_q.numpy()
            assert np.isfinite(pts).all() and np.max(np.abs(pts[:len(body)]-body))<1e-6
            if moving:
                assert np.max(np.abs(pts[pinned]-cloth[:24]))<1e-6
                if step%240==0:print('sleeve',step,flush=True)
            (pts*100).astype('<f4').tofile(f)
    print(name,'complete',flush=True)

if __name__=='__main__':
    wp.set_device('cpu')
    print(nt.__version__,wp.__version__)
    for name in sys.argv[3:] or ['B01_105','B01_96','B01_89','B01_80']:
        run(Path(sys.argv[1]),Path(sys.argv[2]),name)
