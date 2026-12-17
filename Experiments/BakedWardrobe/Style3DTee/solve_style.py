"""Stock Newton Style3D on one shared pattern and a deforming mesh collider."""
from pathlib import Path
import sys
import time
import numpy as np
import newton as nt
from newton.solvers import SolverStyle3D, style3d
import warp as wp


def run(p, out, case, k):
    start = time.monotonic()
    rate, mode = case.split('-')
    rate = int(rate)
    sub = rate//60
    assert rate == sub*60
    dest = out/case/k
    dest.mkdir(parents=True, exist_ok=True)
    data = dict(np.load(out/k/'input.npz'))
    g = dict(np.load(p/'patterns/G1.npz'))
    if mode.startswith("fine"):
        from subdivide import split
        data, g = split(data, g)
    body = data['body'].astype('f')
    tri, rest = data['tri'], data['rest']
    np.testing.assert_array_equal(tri, g['faces'])
    uv = g['rest_uv_cm'].astype(float)*.01
    area = np.linalg.det(uv[:, 1:])/2
    assert area.min() > 0 and not uv[:, 0].any()
    b = nt.ModelBuilder(gravity=(0., 0., -9.81))
    SolverStyle3D.register_custom_attributes(b)
    assert mode in ("standard", "shell", "firm", "fine", "fineShell", "slide", "warp", "shear")
    mu = 0. if mode == "slide" else .30
    ke, kd = (10000. if mode == "firm" else 1000.), .1
    radius = .0015 if mode in ("standard", "fine") else .005
    stiffness = (100., 300. if mode == "warp" else 100., 100. if mode == "shear" else 10.)
    style3d.add_cloth_mesh(b, pos=wp.vec3(0.), rot=wp.quat_identity(), vel=wp.vec3(0.),
        vertices=rest.tolist(), indices=tri.ravel().tolist(), panel_verts=uv.reshape(-1, 2).tolist(),
        panel_indices=list(range(tri.size)), density=.17, particle_radius=radius,
        tri_aniso_ke=wp.vec3(*stiffness), edge_aniso_ke=wp.vec3(2e-5, 1e-5, 5e-6))
    shape = nt.Mesh(body[0].copy(), data['faces'].ravel(), compute_inertia=False,
                    enable_surface_velocity=True)
    b.add_shape_mesh(body=-1, mesh=shape, cfg=b.ShapeConfig(ke=ke, kd=kd, mu=mu, margin=0.))
    m = b.finalize(device='cuda:0')
    m.soft_contact_mu, m.soft_contact_ke, m.soft_contact_kd = mu, ke, kd
    mesh = shape.mesh
    assert mesh.id == m.shape_source_ptr.numpy()[0]
    np.testing.assert_array_equal(m.tri_indices.numpy(), tri)
    recovered = np.linalg.inv(m.tri_poses.numpy().astype(float)).transpose(0, 2, 1)
    np.testing.assert_allclose(recovered, uv[:, 1:], atol=2e-8)
    mass = np.bincount(tri.ravel(), weights=np.repeat(area*.17/3, 3))
    np.testing.assert_allclose(m.particle_mass.numpy(), mass, rtol=3e-6)
    np.testing.assert_allclose(m.style3d.tri_aniso_ke.numpy(), np.tile(stiffness,(len(tri),1)))
    print('rest_error_mm', abs(recovered-uv[:, 1:]).max()*1000, 'mass_g', mass.sum()*1000)
    solver = SolverStyle3D(m, config=SolverStyle3D.Config(iterations=6, linear_iterations=8))
    # The default 31 candidates per primitive saturate on G1. Only enlarge the storage.
    for attr in ("broad_phase_vf", "broad_phase_ee", "broad_phase_ef"):
        buf = getattr(solver.collision, attr)
        setattr(solver.collision, attr, wp.zeros((257, buf.shape[1]), dtype=int, device=m.device))
    pipe = nt.CollisionPipeline(m, soft_contact_gap=.002, soft_contact_max=16384)
    contacts = pipe.contacts()
    x, y, ctrl = m.state(), m.state(), m.control()
    x.particle_q.assign(data['start'].astype('f'))
    solver.rebuild_bvh(x)
    graphs = {}
    prev = body[0]
    path = [x.particle_q.numpy().copy()]
    counts = []
    for i in range(1, 210*sub+1):
        j, t = divmod(max(1, i-30*sub)-1, sub)
        now = body[j]+(body[j+1]-body[j])*((t+1)/sub) if i > 30*sub else body[0]
        mesh.velocities.assign((now-prev)*rate)
        if not np.array_equal(now, prev):
            mesh.points.assign(now)
            mesh.refit()
        np.testing.assert_array_equal(mesh.points.numpy(), now)
        prev = now

        def step():
            x.clear_forces()
            pipe.collide(x, contacts)
            solver.step(x, y, ctrl, contacts, 1./rate)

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
        n = int(contacts.soft_contact_count.numpy()[0])
        assert 0 <= n <= len(q) < contacts.soft_contact_max
        speed = np.linalg.norm(contacts.soft_contact_body_vel.numpy()[:n], axis=1).max(initial=0.)
        c = solver.collision
        candidates = [int(buf.numpy()[0].max()) for buf in (c.broad_phase_vf, c.broad_phase_ee, c.broad_phase_ef)]
        assert max(candidates) < 256, (i, candidates)
        counts.append([n, speed, *candidates])
        path.append(q.copy())
        if i % (sub*30) == 0:
            print(case, k, i//sub, round(time.monotonic()-start, 2), counts[-1], q.min(0), flush=True)
    assert max(row[1] for row in counts) > 0
    np.save(dest/'substeps_m.npy', path)
    np.save(dest/'contacts.npy', counts)
    np.save(dest/'shirt_cm.npy', np.asarray(path[::sub], dtype='d')*100)
    print('max', np.max(counts,axis=0))


if __name__ == '__main__':
    wp.set_device('cuda:0')
    print(nt.__version__, wp.__version__, wp.get_device().name)
    for avatar in sys.argv[4]:
        run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], avatar)
