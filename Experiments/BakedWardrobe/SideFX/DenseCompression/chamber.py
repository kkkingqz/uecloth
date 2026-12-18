"""Optional Vellum pressure constraint for the front of the thorax only."""

import hou
import numpy as np
from solve import acquire, code, geometry, node


def local_pressure(inputs, t, x, fixed, include_cap, global_pressure, volume_scale, volume_exp):
    # X lateral, Y vertical, Z forward (m). Seal the virtual patch to one fixed point.
    a, h, d = x.T
    inside = (d > 0.100) & (abs(h - 0.250) < 0.100) & (abs(a) < 0.162)
    f = t[inside[t].all(1)]
    edges = {(int(i), int(j)) for tri in f for i, j in zip(tri, np.roll(tri, -1))}
    rim = [(j, i) for i, j in edges if (j, i) not in edges]
    ring = dict(rim)
    assert len(ring) == len(rim)
    start = i = next(iter(ring))
    while i in ring:
        i = ring.pop(i)
    assert i == start and not ring
    faces = np.vstack([f, [(i, j, len(x)) for i, j in rim]])
    x = np.vstack([x, np.array([[0, 0.250, 0.095]], "f")])
    assert np.linalg.det(x[faces]).sum() > 0
    np.savez("chamber.npz", f=faces, anchor=x[-1])
    fixed = np.r_[fixed, True]
    # Keep indices identical for the skin, the virtual chamber and its constraint mesh.
    bodygeo = hou.Geometry()
    bodygeo.merge(acquire(*inputs[0]))
    anchor = bodygeo.createPoint()
    anchor.setPosition(x[-1].tolist())
    anchor.setAttribValue("mass", 0.0)
    anchor.setAttribValue("collisionignore", "*")
    if bodygeo.findPointGroup("fixed") is not None:
        bodygeo.findPointGroup("fixed").add(anchor)
    if include_cap:
        # Control: the solver sees the closing fan as well as the constraint SOP.
        bodygeo.createPolygons(faces[len(f) :, ::-1].tolist())
    hou.session.body_anchor = bodygeo
    body = code("anchor_skin", "g.merge(hou.session.body_anchor)")
    con = code("anchor_constraints", "g.createPoint().setPosition((0,.250,.095))", [inputs[1]])
    # Construct the virtual surface independently so unused points keep their indices.
    hou.session.patch = geometry(x, faces, fixed)
    virtual = code("front_patch", "g.merge(hou.session.patch)")
    for src in (body, con, virtual):
        assert acquire(src).intrinsicValue("pointcount") == len(x)
    op = node(
        "vellumconstraints",
        "chest_pressure",
        {
            "constrainttype": "pressure",
            "piecemode": "connectivity",
            "stretchstiffness": volume_scale,
            "stretchstiffnessexp": str(volume_exp),
            "stretchdampingratio": 0.01,
        },
        [(virtual, 0), (con, 0)],
    )
    cons = acquire(op, 1)
    groups = [p for p in cons.prims() if p.attribValue("type") == "pressure"]
    print(
        "Pressure constraints",
        [(len(p.vertices()), p.attribValue("restlength")) for p in groups],
        flush=True,
    )
    assert len(groups) == 1 + int(global_pressure) and len(cons.points()) == len(x)
    return [(body, 0), (op, 1)], x, fixed
