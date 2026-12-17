"""Replay B03 in SI. No post-solve projection or changes to Newton."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import time

import newton as nt
import numpy as np
import warp as wp

poses = runpy.run_path('Automation/newton-cuff.py')['poses']
VBD = nt.solvers.SolverVBD


def inputs(src):
    info = json.loads((src/'manifest.json').read_text())['B03_A_sport']
    path = src/info['file']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == info['sha256'] == (
        'dfffd00531391d3a6dce26caac5e033b7ee0a3aaa32d839ff93e94db8569d8d8')
    return info, dict(np.load(path))


def scene(src, mode, barrier):
    info, data = inputs(src)
    b = nt.ModelBuilder(gravity=tuple(info['gravity_m_s2']))
    body = data['body_m'][0]
    legacy = mode == 'legacy'
    if not legacy:
        mesh = nt.Mesh(body.copy(), data['body_tri'].flatten().astype('i4'), compute_inertia=False, enable_surface_velocity=True)
        cfg = b.ShapeConfig(ke=1000., kd=.1, mu=info['friction'], margin=0.)
        b.add_shape_mesh(body=-1, mesh=mesh, cfg=cfg)
    for key, points in [('body', body), ('cloth', data['cloth_m'])]:
        if not legacy and key == 'body':
            continue
        b.add_cloth_mesh(pos=wp.vec3(0.), rot=wp.quat_identity(), scale=1.,
                         vertices=[wp.vec3(v) for v in points], indices=data[key+'_tri'].ravel().astype('i4'),
                         vel=wp.vec3(0.), density=info['density_kg_m2'], tri_ke=1000., tri_ka=1000.,
                         tri_kd=.0002, edge_ke=.0001, edge_kd=.0001,
                         particle_radius=None if legacy else info['contact_m'])
    b.color()
    m = b.finalize(device='cuda:0')
    m.soft_contact_mu, m.soft_contact_ke, m.soft_contact_kd = info['friction'], 1000., .1
    flags = m.particle_flags.numpy()
    flags[:(len(body) if legacy else 0)+24] |= int(nt.ParticleFlags.KINEMATIC)
    m.particle_flags.assign(flags)
    pipe = None
    if not legacy:
        assert m.shape_flags.numpy()[0] & int(nt.ShapeFlags.COLLIDE_PARTICLES)
        assert mesh.mesh.id == m.shape_source_ptr.numpy()[0]
        pipe = nt.CollisionPipeline(m, soft_contact_gap=.002, soft_contact_max=16384 if mode == 'vertex' else 49152,
                                    enable_rigid_soft_full_surface_contact=mode != 'vertex')
    solver = VBD(m, iterations=10, particle_enable_self_contact=True,
                 particle_self_contact_margin=info['contact_m'], particle_self_contact_gap=.002,
                 particle_enable_tile_solve=False, collision_pipeline=pipe,
                 collision_frequency_type={} if legacy else {
                     VBD.CollisionSlot.RIGID: VBD.CollisionFrequencyType.PRE_POST_INIT},
                 rigid_soft_contact_use_log_barrier=barrier, rigid_soft_enable_dat=mode == 'dat')
    return m, solver, None if legacy else mesh.mesh, info, data


def normals(solver, body, faces):
    # Recompute Newton's cached reference directions at each change of pose.
    from newton._src.geometry.soft_contacts_mesh import _mesh_feature_data
    features = solver.collision_pipeline._soft_mesh_contact_data.rigid_features
    mesh = nt.Mesh(body, faces.flatten().astype('i4'), compute_inertia=False)
    # Preserve canonical labels from the bind pose. Newton sorts by position.
    mesh._canonical_ids = solver.model.shape_source[0]._canonical_vertex_ids()
    assert len(set(mesh._canonical_ids)) == len(body)
    vertices, nv, edges, ne = _mesh_feature_data(mesh)
    assert np.array_equal(vertices, features[0].numpy()[:, 1])
    assert np.array_equal(edges, features[2].numpy()[:, 1:])
    features[1].assign(nv)
    features[3].assign(ne)


def reaction(c, obs):
    n = int(c.soft_contact_count.numpy()[0])
    assert 0 <= n < c.soft_contact_max
    if n == 0:
        return np.zeros(14)
    ids = c.soft_contact_indices.numpy()[:n]
    types = (ids >= 0).sum(1)
    vel = c.soft_contact_body_vel.numpy()[:n]
    w = obs.contact_f.numpy()[c.rigid_contact_max:c.rigid_contact_max+n].astype(float)
    norm = np.linalg.norm(w[:, :3], axis=1)
    active = norm > 0
    assert types.min() > 0 and np.isfinite(w).all()
    return np.r_[np.bincount(types, minlength=4)[1:], np.bincount(types[active], minlength=4)[1:],
                 w[active].sum(0), norm.sum(), np.linalg.norm(vel, axis=1).max()]


def run(src, out, name, frames=600):
    shared = name.startswith("restart_")
    mode, rate = name.removeprefix("restart_").split('-')
    barrier = mode.endswith('_log')
    mode = mode.removesuffix('_log')
    hz = 240 if rate == "burst" else int(rate)
    assert mode in ('legacy', 'vertex', 'full', 'dat') and hz in (240, 480)
    sub = hz//60
    assert rate != "burst" or mode == "legacy"
    start = time.monotonic()
    m, solver, mesh, info, data = scene(src, mode, barrier)
    body = data['body_m'][0]
    cloth = data['cloth_m']
    x, y, ctrl = m.state(), m.state(), m.control()
    obs = None if mesh is None else solver.observables(contacts=solver.contacts, kinds={VBD.ObservableKind.CONTACT_F})
    contacts = nt.CollisionPipeline(m).contacts() if mesh is None else None
    tri = data['cloth_tri']
    matrices = m.tri_poses.numpy()
    np.testing.assert_allclose(matrices[-len(tri):], poses(cloth, tri), atol=.001, rtol=1e-5)
    schedule = [(j,t+1,n) for j in range(frames)
                for n in [8 if rate == "burst" and 240 <= j < 295 else sub] for t in range(n)]
    steps = len(schedule)
    trace = np.zeros((steps+1, 16))
    gravity = m.gravity.numpy()
    info_self = solver.trimesh_collision_info
    keys = ('vertex_colliding_triangles', 'edge_colliding_edges')
    caps = [getattr(info_self, key+'_buffer_sizes').numpy() for key in keys]
    print(name, 'capacities', [int(c.min()) for c in caps], flush=True)
    graphs = {}
    initial = cloth
    if shared:
        # Restore a common pre-bend pose with a finite-difference velocity.
        ref = np.memmap(out/'legacy-240.raw', '<f4', 'r').reshape(-1, 1200, 3)[959:961]*.01
        first = 0 if mesh is None else 696
        initial = ref[1, 696:]
        x.particle_q.assign(ref[1, first:])
        x.particle_qd.assign((ref[1, first:]-ref[0, first:])*240)
        matrices[-len(tri):] = poses(data['rest_m'], tri)
        m.tri_poses.assign(matrices)
        assert np.array_equal(body, data['body_m'][240])
    with (out/(name+'.raw')).open('wb') as f:
        (np.vstack([body, initial])*100).astype('<f4').tofile(f)
        for i in range(1, steps+1):
            j, t, count = schedule[i-1]
            if shared:
                j += 240
            dt = 1/(60*count)
            a, b = data['body_m'][j:j+2]
            prev, body = body, a+(b-a)*(t/count)
            if mesh is None:
                ctrl.particle_target_q[:len(body)].assign(body)
            else:
                mesh.velocities.assign((body-prev)*hz)
                if not np.array_equal(body, prev):
                    mesh.points.assign(body)
                    mesh.refit()
                    if mode != 'vertex':
                        normals(solver, body, data['body_tri'])
                assert np.array_equal(mesh.points.numpy(), body)
            if not shared and i <= 40*sub:
                gravity[:] = np.array(info['gravity_m_s2'])*(i/(40*sub))
                m.gravity.assign(gravity)
                matrices[-len(tri):] = poses(cloth+(data['rest_m']-cloth)*(i/(40*sub)), tri)
                m.tri_poses.assign(matrices)
            if i % 40 == 1:
                solver.rebuild_bvh(x)
            def step():
                x.clear_forces()
                solver.step(x, y, ctrl, contacts, dt, observables=obs)
            if i <= 2:
                step()
            else:
                graph_id = (count, i%2)
                if graph_id not in graphs:
                    with wp.ScopedCapture() as capture:
                        step()
                    graphs[graph_id] = capture.graph
                wp.capture_launch(graphs[graph_id])
            x, y = y, x
            q = x.particle_q.numpy()
            assert np.isfinite(q).all() and np.max(np.abs(q[-504:-480]-cloth[:24])) < 1.e-6
            if mesh is None:
                assert np.max(np.abs(q[:696]-body)) < 1.e-6
            else:
                trace[i, :14] = reaction(solver.contacts, obs)
                q = np.vstack((body, q))
            for k, key in enumerate(keys):
                counts = getattr(info_self, key+'_count').numpy()
                assert (counts <= caps[k]).all()
                trace[i, 14+k] = counts.max()
            (q*100).astype('<f4').tofile(f)
            if i%hz == 0 or i == steps:
                print(name, i, round(time.monotonic()-start, 2), trace[i, :6].astype(int), flush=True)
    np.save(out/(name+'.npy'), trace)


if __name__ == '__main__':
    wp.set_device('cuda:0')
    print(nt.__version__, wp.__version__, wp.get_device().name)
    for name in sys.argv[4:]:
        run(Path(sys.argv[1]), Path(sys.argv[2]), name, int(sys.argv[3]))
