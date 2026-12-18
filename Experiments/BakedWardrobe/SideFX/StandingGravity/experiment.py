"""SF7.1. Free settling of all mobile zones of the SF7.0 skin."""

import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import hou
import numpy as np

here = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(here / "CuffCompression"), str(here / "Exchange")]
import solve as sf
from scene import guard
from solve import acquire, code, geometry, node


def shell(d):
    m = d["mobility"]
    f = d["faces"]
    ids, t = np.unique(f[(m[f] > 0).any(1)], return_inverse=True)
    t = t.reshape(-1, 3)
    assert np.count_nonzero(m[ids]) == np.count_nonzero(m)
    points = d["vertices_cm"][ids][:, [0, 2, 1]] * [0.01, 0.01, -0.01]
    edges = {(int(i), int(j)) for row in t for i, j in zip(row, np.roll(row, -1))}
    rim = [(j, i) for i, j in sorted(edges) if (j, i) not in edges]
    ring = dict(rim)
    assert len(ring) == len(rim)
    caps = []
    tri = []
    while ring:
        start = i = next(iter(ring))
        loop = []
        while i in ring:
            loop.append(i)
            j = ring.pop(i)
            tri.append([i, j, len(ids) + len(caps)])
            i = j
        assert i == start and not m[ids[loop]].any()
        caps.append(points[loop].mean(0))
    x = np.vstack([points, caps]).astype("f")
    t = np.vstack([t, tri])
    mob = np.r_[m[ids], np.zeros(len(caps))]
    edges = Counter((int(i), int(j)) for row in t for i, j in zip(row, np.roll(row, -1)))
    assert all(v == 1 and edges[j, i] == 1 for (i, j), v in edges.items())
    print(len(ids), len(caps), np.linalg.det(x[t].astype(float)).sum() / 6, flush=True)
    return ids, x, t, mob


def run(case, fixture=None):
    assert case in ("zero", "medium", "strong", "strong_dense", "strong_dense_vent")
    src = Path(os.environ["SF70"])
    guard("standing " + case)
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.setFps(60)
    steps = 60 if case == "zero" else 120 if "dense" in case else 180
    if fixture is not None:
        steps = fixture.steps
    hou.playbar.setFrameRange(1, steps + 1)
    hou.setFrame(1)
    sf.obj = hou.node("/obj").createNode("geo", "standing", run_init_scripts=False)
    rig = np.load(src / "rig.npz")
    ids, x, t, m = shell(rig if fixture is None else fixture.skin(rig))
    if hasattr(fixture, "partition"):
        x, t, m = fixture.partition(x, t, m)
    fixed = m == 0
    skin = geometry(x, t, fixed)
    skin.createPointGroup("moving").add([skin.point(int(i)) for i in np.flatnonzero(~fixed)])
    skin.addAttrib(hou.attribType.Point, "collisionignore", "")
    skin.setPointStringAttribValues("collisionignore", ["*" if a else "" for a in fixed])
    hou.session.surface = skin
    source = code("skin", "g.merge(hou.session.surface)")
    membrane = sf.constraints(
        source,
        "membrane",
        {
            "constrainttype": "cloth",
            "domass": "calcvarying",
            "density": 4.0 if "dense" in case else 0.75,
            "dothickness": "on",
            "thickness": 0.0005,
            "pingroup": "fixed",
            "pintype": "hard",
            "pinrotation": "none",
            "matchanimation": 1,
            "stretchstiffness": getattr(fixture, "membrane_scale", 1.0),
            "stretchstiffnessexp": str(getattr(fixture, "membrane_exp", 1)),
            "stretchdampingratio": 0.025,
            "bendstiffness": 1.0,
            "bendstiffnessexp": "-4",
            "benddampingratio": 0.02,
        },
    )
    pin = node(
        "vellumconstraints",
        "support",
        {
            "constrainttype": "pin",
            "grouptype": "points",
            "group": "moving",
            "pintype": "soft",
            "pinrotation": "none",
            "matchanimation": 1,
            "stretchstiffness": 1.0,
            "stretchstiffnessexp": "1",
            "stretchdampingratio": getattr(fixture, "pin_damping", 0.2),
            **({"dostretchvelblend": 1, "stretchvelblend": fixture.blend} if getattr(fixture, "blend", 0) else {}),
        },
        [(membrane, 0), (membrane, 1)],
    )
    mass = np.asarray(acquire(pin).pointFloatAttribValues("mass"))
    assert np.all(mass[fixed] == 0) and np.all(mass[~fixed] > 0)
    pin_geometry = pin
    if "mass_scale" in rig:
        # Scale the point masses before pressure and compute the support from the same masses.
        factors = np.ones(len(mass))
        factors[: len(ids)] = rig["mass_scale"][ids]
        assert np.isfinite(factors).all() and np.all(factors > 0)
        mass = (mass * factors).astype("f").astype(float)
        hou.session.regional_mass = mass.astype("f").tobytes()
        pin_geometry = code(
            "regional_mass",
            'g.setPointFloatAttribValuesFromString("mass",hou.session.regional_mass)',
            [(pin, 0)],
        )
    scale = 0.025 if case.startswith("strong") else 0.012
    if getattr(fixture, "variant", None) == "panel":
        scale = 0.012
    scale *= getattr(fixture, "support_travel", 1.0)
    k = mass * 9.81 / np.maximum(0.00001, scale * m**1.5)
    hou.session.k = k
    mapped = code(
        "regional_stiffness",
        """
for p in g.prims():
    if p.attribValue('type')=='pin':
        i=p.points()[0].number()
        p.setAttribValue('stiffness',float(hou.session.k[i]))
""",
        [(pin, 1)],
    )
    inputs = [(pin_geometry, 0), (mapped, 0)]
    if "vent" not in case:
        vol = node(
            "vellumconstraints",
            "volume",
            {
                "constrainttype": "pressure",
                "piecemode": "connectivity",
                "stretchstiffness": getattr(fixture, "volume_scale", 1.0),
                "stretchstiffnessexp": str(getattr(fixture, "volume_exp", 9)),
                "stretchdampingratio": 0.01,
            },
            inputs,
        )
        inputs = [(vol, 0), (vol, 1)]
    if "mass_scale" in rig:
        np.testing.assert_array_equal(acquire(*inputs[0]).pointFloatAttribValues("mass"), mass)
    cons = acquire(*inputs[1])
    counts = Counter(p.attribValue("type") for p in cons.prims())
    assert counts["pin"] == sum(~fixed)
    assert counts["pressure"] == getattr(fixture, "pressure_count", int("vent" not in case))
    stiffness = np.zeros(len(x))
    for p in cons.prims():
        if p.attribValue("type") == "pin":
            stiffness[p.points()[0].number()] = p.attribValue("stiffness")
    np.testing.assert_allclose(stiffness, k, rtol=1e-5)
    if fixture is None:
        core = node("file", "core", {"file": str(src / "smooth" / "SMOOTH_SURFACE.bgeo.sc")})
    else:
        core = fixture.colliders()
    assert acquire(core).intrinsicValue("pointcount") > 0
    settings = {
        "solvermode": "full",
        "simulationtype": "dynamic",
        "substeps": 3,
        "niter": 45,
        "gravityy": 0.0 if case == "zero" else -9.81,
        "veldamping": 0.5,
        "enablecollisions": 1,
        "doselfcollisions": 1,
        "collisionsiter": 6,
        "postcollisioniter": 2,
        "friction": 1,
        "selffriction": 1,
        "static_threshold": 0.3,
        "dynamic_scale": 0.3,
        "winddrag": 0.0,
        "oclgraphcolor": 1,
        "oclneighborsearch": 1,
    }
    targets = None
    if hasattr(fixture, "animate"):
        inputs, targets, fixed = fixture.animate(inputs, settings, ids, t, x, fixed)
    op = node("vellumsolver", "solve", settings, [*inputs, (core, 0)])
    if hasattr(fixture, "configure_solver"):
        fixture.configure_solver(op)
    print(counts, mass.sum(), k.max(), flush=True)
    high_mobility = m > (0.9 * m.max() if "mass_scale" in rig else 0.9)
    path = []
    start = time.monotonic()
    with open("progress.jsonl", "x") as stream:
        for frame in range(steps + 1):
            hou.setFrame(frame + 1)
            geo = acquire(op)
            if hasattr(fixture, "record"):
                fixture.record(geo)
            y = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)
            target = x if targets is None else targets[frame]
            if frame == 0:
                np.testing.assert_allclose(y, target, atol=1e-7)
            err = np.linalg.norm(y[fixed] - target[fixed], axis=1).max()
            assert err < 1.0e-6 and np.isfinite(y).all(), (frame, err)
            delta = (y[: len(x)] - target[: len(x)]) * 1000
            print(
                json.dumps(
                    {
                        "frame": frame,
                        "down_mm": float(-delta[high_mobility, 1].mean()),
                        "max_mm": float(np.linalg.norm(delta, axis=1).max()),
                        "locked_mm": float(err * 1000),
                    }
                ),
                file=stream,
                flush=True,
            )
            path.append(y[:, [0, 2, 1]] * np.array([1, -1, 1], "f"))
    np.savez("trajectory.npz", x=path, ids=ids, mobility=m, faces=t, stiffness=stiffness, mass=mass)
    Path("audit.json").write_text(
        json.dumps(
            {
                "case": case,
                "steps": steps,
                "seconds": time.monotonic() - start,
                "scale": scale,
                "settings": sf.config,
                "counts": counts,
                "warnings": sorted(sf.warnings),
            },
            indent=2,
            default=str,
        )
    )
    guard("done")


if __name__ == "__main__":
    run(sys.argv[1])
