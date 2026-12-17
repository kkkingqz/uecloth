"""01.8.1 Newton adapter. Physics and integration are Newton's SolverStyle3D."""
import time

import newton as nt
from newton.solvers import SolverStyle3D, style3d
import numpy as np
import warp as wp

import cloth_exchange as ex


@wp.kernel
def apply_drive(counter: wp.array[int], sub: int, loads: wp.array[wp.vec3],
                weights: wp.array[float], targets: wp.array2d[wp.vec3],
                pin_index: wp.array[int], q: wp.array[wp.vec3], f: wp.array[wp.vec3]):
    j = wp.tid()
    t = counter[0]
    f[j] = weights[j]*loads[t//sub]
    k = pin_index[j]
    if k >= 0:
        alpha = float(t%sub+1)/float(sub)
        q[j] = wp.lerp(targets[t//sub,k],targets[t//sub+1,k],alpha)


@wp.kernel
def slide(ids: wp.array[int], mass: wp.array[float], start: wp.array[wp.vec3],
          q: wp.array[wp.vec3], v: wp.array[wp.vec3]):
    # One short rigid, frictionless slider. Preserve horizontal momentum.
    dx = float(0.0)
    vx = float(0.0)
    total = float(0.0)
    for k in range(ids.shape[0]):
        j = ids[k]
        dx += mass[j]*(q[j][0]-start[j][0])
        vx += mass[j]*v[j][0]
        total += mass[j]
    for k in range(ids.shape[0]):
        j = ids[k]
        q[j] = start[j]+wp.vec3(dx/total,0.0,0.0)
        v[j] = wp.vec3(vx/total,0.0,0.0)


@wp.kernel
def record(counter: wp.array[int], q: wp.array[wp.vec3], out: wp.array2d[wp.vec3]):
    j = wp.tid()
    out[counter[0],j] = q[j]


@wp.kernel
def advance(counter: wp.array[int]):
    counter[0] += 1


def initialize():
    ex.require(nt.__version__=='1.9.0' and wp.__version__=='1.20.1','check Newton and Warp versions')
    wp.init()
    wp.set_device('cuda:0')
    gpu = wp.get_device()
    ex.require(gpu.is_cuda,'CUDA required')
    return gpu.name


def build(scene, materials, mass_mode='matched'):
    m,a = scene
    ex.require(not len(a['body_tri']) and not a['gravity_m_s2'].any(), 'only isolated panels')
    ex.require(mass_mode in ('matched','native'),'unknown mass mode')
    builder = nt.ModelBuilder(gravity=(0.,0.,0.))
    SolverStyle3D.register_custom_attributes(builder)
    stiffness = np.array([materials[k] for k in m['panels']])[a['panel']]
    style3d.add_cloth_mesh(builder, pos=wp.vec3(0.),rot=wp.quat_identity(),vel=wp.vec3(0.),
        vertices=a['build_m'].tolist(),indices=a['tri'].ravel().tolist(),
        panel_verts=a['uv_m'].tolist(),panel_indices=a['uv_tri'].ravel().tolist(),
        density=m['density_kg_m2'],tri_aniso_ke=[wp.vec3(*k) for k in stiffness],
        edge_aniso_ke=wp.vec3(*materials['bend']),particle_radius=.002)
    model = builder.finalize(device='cuda:0')
    model.set_gravity((0.,0.,0.))
    model.soft_contact_mu = m['contact']['friction']
    np.testing.assert_array_equal(model.tri_indices.numpy(),a['tri'])
    np.testing.assert_allclose(model.particle_q.numpy(),a['build_m'],atol=2e-8)
    np.testing.assert_allclose(model.style3d.tri_aniso_ke.numpy(),stiffness,rtol=2e-6)
    uv = a['uv_m'][a['uv_tri']]
    D = uv[:,1:]-uv[:,:1]
    rest = np.linalg.inv(model.tri_poses.numpy().astype(float)).transpose(0,2,1)
    np.testing.assert_allclose(rest,D,atol=2e-8)
    area = np.linalg.det(D)/2
    np.testing.assert_allclose(model.tri_areas.numpy(),area,rtol=2e-6)
    native = model.particle_mass.numpy().astype(float)
    expected = np.bincount(a['tri'].ravel(),weights=np.repeat(area*m['density_kg_m2']/3,3))
    np.testing.assert_allclose(native,expected,rtol=2e-6)
    if mass_mode=='matched':
        model.particle_mass.assign(a['mass_kg'].astype('f4'))
        model.particle_inv_mass.assign((1/a['mass_kg']).astype('f4'))
    actual = model.particle_mass.numpy().astype(float)
    np.testing.assert_allclose(actual,native if mass_mode=='native' else a['mass_kg'],rtol=2e-6)
    flags = model.particle_flags.numpy().copy()
    flags[a['pins']] &= ~int(nt.ParticleFlags.ACTIVE)
    model.particle_flags.assign(flags)
    np.testing.assert_array_equal(np.flatnonzero((model.particle_flags.numpy()&int(nt.ParticleFlags.ACTIVE))==0),
                                  a['pins'])
    # Recover both seam lengths from the inverse rest matrices on the GPU.
    recovered = np.concatenate([np.zeros_like(rest[:,:1]),rest],axis=1)
    edges = {}
    for face,points in zip(a['uv_tri'],recovered):
        for i in range(3):
            edges[tuple(sorted((face[i],face[i-1])))] = np.linalg.norm(points[i]-points[i-1])
    sides = [sum(edges[tuple(sorted(e))] for e in zip(ids,ids[1:]))*1000 for ids in a['seam_pairs'].T]
    if len(a['seam_pairs']):
        np.testing.assert_allclose(sides,np.linalg.norm(np.diff(a['uv_m'][a['seam_pairs']],axis=0),
                                                       axis=2).sum(0)*1000,atol=2e-5)
    audit = dict(nodes=len(actual),faces=len(rest),rest_error_mm=abs(rest-D).max()*1000,
                 mass_g=actual.sum()*1000,native_delta_pct=abs(native/a['mass_kg']-1).max()*100,
                 mass_delta_pct=abs(actual/a['mass_kg']-1).max()*100,
                 side1_mm=sides[0],side2_mm=sides[1])
    return model,audit


def simulate(scene, model, iterations=6, linear=8, multiplier=1, contact=True, capture=True, frames=None, iteration_rail=False):
    m,a = scene
    sub = m['substeps']*multiplier
    count = (frames or len(a['force_N']))*sub
    dt = 1/(m['hz']*sub)
    cfg = SolverStyle3D.Config(iterations=iterations,linear_iterations=linear)
    solver = SolverStyle3D(model,config=cfg)
    if not contact:
        solver.collision = None
    state,other = model.state(),model.state()
    state.particle_q.assign(a['start_m'].astype('f4'))
    state.particle_qd.assign(a['velocity_m_s'].astype('f4'))
    np.testing.assert_allclose(state.particle_q.numpy(),a['start_m'],atol=2e-8)
    control = model.control()
    pipeline = nt.CollisionPipeline(model)
    contacts = pipeline.contacts()
    pipeline.collide(state,contacts)
    size = len(a['mass_kg'])
    index = np.full(size,-1,'i4')
    index[a['pins']] = np.arange(len(a['pins']))
    pins = wp.array(index,dtype=int)
    targets = wp.array(a['pin_target_m'],dtype=wp.vec3)
    forces = wp.array(a['force_N'],dtype=wp.vec3)
    weights = wp.array(a['load_weights'],dtype=float)
    rail = wp.array(a['rail'],dtype=int)
    if iteration_rail:
        from style3d_rail import install
        ex.require(len(a['rail']) and contact,'rail hook requires a slider and collision path')
        install(solver.collision,rail,model.particle_mass)
    counter = wp.zeros(1,dtype=int)
    output = wp.empty((count,size),dtype=wp.vec3)
    start = wp.clone(state.particle_q)

    def once(x,y):
        wp.launch(apply_drive,size,inputs=[counter,sub,forces,weights,targets,pins,x.particle_q,x.particle_f])
        solver.step(x,y,control,contacts,dt)
        if len(a['rail']):
            wp.launch(slide,1,inputs=[rail,model.particle_mass,start,y.particle_q,y.particle_qd])
        wp.launch(record,size,inputs=[counter,y.particle_q,output])
        wp.launch(advance,1,inputs=[counter])

    ex.require(count%2==0,'even step count required')
    if capture:
        with wp.ScopedCapture() as graph:
            once(state,other)
            once(other,state)
    wp.synchronize()
    begin = time.perf_counter()
    for _ in range(count//2):
        if capture:
            wp.capture_launch(graph.graph)
        else:
            once(state,other)
            once(other,state)
    wp.synchronize()
    elapsed = time.perf_counter()-begin
    ex.require(counter.numpy()[0]==count,'CUDA step count')
    pos = np.concatenate([start.numpy()[None],output.numpy()]).astype(float)
    ex.require(np.isfinite(pos).all(),'nonfinite trajectory')
    return dict(position_m=pos,time_s=np.arange(count+1)*dt),elapsed
