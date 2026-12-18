"""Carry forward the tape skirt from SF7 contact, with all particles unpinned."""

import json
import os
from pathlib import Path

import hou
import numpy as np
from simulate import acquire, animated, code, constraints, geometry, node, yup
from tracks import rig

REFERENCE = Path(os.environ["CONTACT"]) / "tape"


def colliders(trial, core):
    # Cover the non-simulated parts of the legs, just as in the stationary control.
    f = rig["faces"]
    p = rig["vertices_cm"] * 0.01
    mask = (rig["mobility"][f] == 0).all(1) & (p[f, 2].min(1) < 0.2)
    ids, ix = np.unique(f[mask], return_inverse=True)
    sequence = yup(trial.p[:, ids])
    hou.session.limbs = geometry(sequence[0], ix.reshape(-1, 3), np.zeros(len(ids), bool))
    mesh = code("limb_rest", "g.merge(hou.session.limbs)")
    pose = animated("limbs_pose", sequence, (mesh, 0))
    return node("merge", "combined_collision", inputs=[(core, 0), (pose, 0)])


def make_skirt(n):
    with np.load(REFERENCE / "garment.npz") as data:
        grip = data["grip"]
        f = data["f"]
        rest = data["rest"]
        start = data["path"][0]
    if str(rig.get("body_id", "S")) in ("B", "T"):
        start = np.load("../opened_skirt.npy")
        assert start.shape == rest.shape and np.isfinite(start).all()
    assert not grip.any() and len(rest) == 26 * 104
    np.savez("garment.npz", grip=grip, f=f, rest=rest, n=n, start=start)
    params = json.loads((REFERENCE / "audit.json").read_text())["settings"]["garment"]
    hou.session.skirt = geometry(yup(rest), f, grip)
    op = constraints(code("skirt_rest", "g.merge(hou.session.skirt)"), "garment", params)
    # Generate the extra distance constraints on the garment before merging with the skin.
    ring = rest[:520].reshape(5, 104, 3)
    hou.session.lengths = np.linalg.norm(ring - np.roll(ring, -5, axis=1), axis=2).flatten().tolist()
    tape = code(
        "tape",
        """
c=next(p for p in g.prims() if p.attribValue('type')=='distance')
assert c.attribValue('stiffness')==1000.
attrs=[(a.name(),c.attribValue(a)) for a in g.primAttribs()]
points=g.points()
for i,d in enumerate(hou.session.lengths):
    line=g.createPolygon(is_closed=False)
    line.addVertex(points[i])
    line.addVertex(points[i//104*104+(i+5)%104])
    for key,val in attrs:
        if key in ('restlength','restlengthorig'):
            val=d
        line.setAttribValue(key,val)
    assert abs(line.attribValue('restlength')-d)<1.e-6
""",
        [(op, 1)],
    )
    assert len(acquire(tape).prims()) == len(acquire(op, 1).prims()) + 520
    hou.session.opened_skirt = yup(start).tobytes()
    opened = code(
        "skirt_opened",
        """
g.setPointFloatAttribValuesFromString('P',hou.session.opened_skirt)
g.addAttrib(hou.attribType.Point,'trp_region',(0.,0.,0.))
g.addAttrib(hou.attribType.Point,'trp_amp',0.)
""",
        [(op, 0)],
    )
    return opened, tape, start, grip


def dress(trial, parts, target, locked):
    n = len(locked)
    trial.fabric_start = n
    opened, tape, start, grip = make_skirt(n)
    points = node("merge", "body_and_skirt", inputs=[parts[0], (opened, 0)])
    merged = node("merge", "coupled_constraints", inputs=[parts[1], (tape, 0)])
    hou.session.merged = merged.geometry().freeze()
    assert not merged.errors()
    for msg in merged.warnings():
        print("merge", msg, flush=True)
    belt = hou.session.merged.prims()[-520:]
    for i, line in enumerate(belt):
        assert [p.number() for p in line.points()] == [n + i, n + i // 104 * 104 + (i + 5) % 104]
        assert line.attribValue("type") == "distance"
    fixed = code("frozen_constraints", "g.merge(hou.session.merged)")
    geom = acquire(points)
    mass = np.asarray(geom.pointFloatAttribValues("mass"))[n:]
    assert np.all(mass > 0)
    np.testing.assert_allclose(mass.sum() * 1000, 120.97554, atol=0.001)
    assert not np.any(geom.pointFloatAttribValues("trp_amp")[n:])
    assert not np.any(geom.pointFloatAttribValues("trp_region")[n * 3 :])
    print(
        "Skirt, unpinned vertices, mass g, extra links",
        len(mass),
        mass.sum() * 1000,
        len(belt),
        flush=True,
    )
    return (
        [(points, 0), (fixed, 0)],
        np.concatenate([target, np.broadcast_to(yup(start), (len(target), len(start), 3))], axis=1),
        np.r_[locked, grip],
    )
