"""Tee-A01 on animated Anny. SI, unpinned cloth, unchanged Newton VBD."""
from pathlib import Path
import sys
import time
import numpy as np
import newton as nt
import warp as wp

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'FabricMechanics'))
from vbd_run import VBD, normals, poses


def run(out, k, case):
    rate = int(case.split("-")[0])
    rings = 1 if "-local" in case else 2
    mu = 0. if case.endswith("-slide") else .30
    start = time.monotonic()
    dest = out/case/k
    dest.mkdir(exist_ok=True, parents=True)
    sub = rate//60
    assert rate == 60*sub and sub > 0
    data = dict(np.load(out/k/'input.npz'))
    body = data['body'].astype('f')
    rest, tri = data['rest'], data['tri']
    b = nt.ModelBuilder(gravity=(0., 0., -9.81))
    shape = nt.Mesh(body[0].copy(), data['faces'].ravel(), compute_inertia=False,
                    enable_surface_velocity=True)
    cfg = b.ShapeConfig(ke=1000., kd=.1, mu=mu, margin=0.)
    b.add_shape_mesh(body=-1, mesh=shape, cfg=cfg)
    b.add_cloth_mesh(pos=wp.vec3(0.), rot=wp.quat_identity(), scale=1.,
                     vertices=[wp.vec3(v) for v in rest], indices=tri.ravel(),
                     vel=wp.vec3(0.), density=.17, tri_ke=1000., tri_ka=1000.,
                     tri_kd=.0002, edge_ke=.0001, edge_kd=.0001, particle_radius=.0015)
    b.color()
    m = b.finalize(device='cuda:0')
    m.soft_contact_mu, m.soft_contact_ke, m.soft_contact_kd = mu, 1000., .1
    mesh = shape.mesh
    assert mesh.id == m.shape_source_ptr.numpy()[0]
    np.testing.assert_allclose(m.tri_poses.numpy(), poses(rest, tri), atol=.003, rtol=1e-4)
    pipe = nt.CollisionPipeline(m, soft_contact_gap=.002, soft_contact_max=65536,
                                enable_rigid_soft_full_surface_contact=True)
    solver = VBD(m, iterations=10, particle_enable_self_contact=True,
                 particle_self_contact_margin=.0015, particle_self_contact_gap=.002,
                 particle_topological_contact_filter_threshold=rings,
                 particle_vertex_contact_buffer_size=256 if rings == 1 else 32,
                 particle_edge_contact_buffer_size=512 if rings == 1 else 64,
                 particle_enable_tile_solve=False, collision_pipeline=pipe,
                 collision_frequency_type={VBD.CollisionSlot.RIGID: VBD.CollisionFrequencyType.PRE_POST_INIT},
                 rigid_soft_contact_use_log_barrier=True, rigid_soft_enable_dat=False)
    x, y, ctrl = m.state(), m.state(), m.control()
    x.particle_q.assign(data['start'].astype('f'))
    solver.rebuild_bvh(x)
    info = solver.trimesh_collision_info
    keys = ('vertex_colliding_triangles', 'edge_colliding_edges')
    caps = [getattr(info, key+'_buffer_sizes').numpy() for key in keys]
    prev = body[0]
    graphs = {}
    path = [x.particle_q.numpy().copy()]
    trace = []
    print(k, rate, 'capacity', [c.min() for c in caps], flush=True)
    for i in range(1, 210*sub+1):
        j, t = divmod(max(1, i-30*sub)-1, sub)
        now = body[j] + (body[j+1]-body[j])*((t+1)/sub) if i > 30*sub else body[0]
        mesh.velocities.assign((now-prev)*rate)
        if not np.array_equal(now, prev):
            mesh.points.assign(now)
            mesh.refit()
            normals(solver, now, data['faces'])
        np.testing.assert_array_equal(mesh.points.numpy(), now)
        prev = now
        if i % 40 == 1:
            solver.rebuild_bvh(x)

        def step():
            x.clear_forces()
            solver.step(x, y, ctrl, None, 1./rate)

        if i <= 2:
            step()
        else:
            if i%2 not in graphs:
                with wp.ScopedCapture() as capture:
                    step()
                graphs[i%2] = capture.graph
            wp.capture_launch(graphs[i%2])
        x, y = y, x
        q = x.particle_q.numpy()
        assert np.isfinite(q).all()
        n = int(solver.contacts.soft_contact_count.numpy()[0])
        assert 0 <= n < solver.contacts.soft_contact_max
        counts = [getattr(info, key+'_count').numpy() for key in keys]
        assert all((c <= cap).all() for c, cap in zip(counts, caps)), (i, [c.max() for c in counts])
        trace.append([n, *[c.max() for c in counts]])
        path.append(q.copy())
        if i % (sub*30) == 0:
            print(k, rate, i//sub, round(time.monotonic()-start, 2), trace[-1], q.min(0), flush=True)
    np.save(dest/'substeps_m.npy', path)
    np.save(dest/'contacts.npy', trace)
    np.save(dest/'shirt_cm.npy', np.asarray(path[::sub], dtype='d')*100)


if __name__ == '__main__':
    wp.set_device('cuda:0')
    print(nt.__version__, wp.__version__, wp.get_device().name)
    for avatar in sys.argv[3]:
        run(Path(sys.argv[1]), avatar, sys.argv[2])
