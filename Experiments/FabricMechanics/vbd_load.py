"""Known gravity load and unloaded control. Sum reactions on a fixed mesh."""
from pathlib import Path
import sys

import newton as nt
import numpy as np
import warp as wp

from vbd_run import VBD, reaction


def measure(full, loaded):
    b = nt.ModelBuilder(gravity=(0., 0., -9.81 if loaded else 0.))
    floor = nt.Mesh(np.array([[-.2,-.2,0],[.2,-.2,0],[.2,.2,0],[-.2,.2,0]], 'f4'),
                    np.array([0,1,2,0,2,3], 'i4'), compute_inertia=False)
    b.add_shape_mesh(body=-1, mesh=floor, cfg=b.ShapeConfig(ke=1000., kd=.1, mu=.45, margin=0.))
    z = .002 if loaded else .012
    b.add_cloth_mesh(pos=wp.vec3(0.), rot=wp.quat_identity(), scale=1., vel=wp.vec3(0.),
                     vertices=[wp.vec3(.02,-.01,z), wp.vec3(.04,-.01,z), wp.vec3(.03,.01,z)],
                     indices=[0,1,2], density=50., tri_ke=1000., tri_ka=1000., tri_kd=.0002,
                     particle_radius=.002)
    b.color()
    m = b.finalize(device='cuda:0')
    m.soft_contact_mu, m.soft_contact_ke, m.soft_contact_kd = .45, 1000., .1
    pipe = nt.CollisionPipeline(m, soft_contact_gap=.002, soft_contact_max=128,
                                enable_rigid_soft_full_surface_contact=full)
    solver = VBD(m, iterations=10, collision_pipeline=pipe, particle_enable_tile_solve=False,
                 collision_frequency_type={VBD.CollisionSlot.RIGID: VBD.CollisionFrequencyType.PRE_POST_INIT})
    obs = solver.observables(contacts=solver.contacts, kinds={VBD.ObservableKind.CONTACT_F})
    x, y = m.state(), m.state()
    ctrl = m.control()
    for i in range(120):
        solver.step(x, y, ctrl, None, 1/240, observables=obs)
        x, y = y, x
    r = reaction(solver.contacts, obs)
    print(full, loaded, m.particle_mass.numpy().sum(), r, flush=True)
    return r


if __name__ == '__main__':
    wp.set_device('cuda:0')
    trace = np.array([measure(full, load) for full in (False, True) for load in (False, True)])
    np.save(Path(sys.argv[1])/'loads.npy', trace)
