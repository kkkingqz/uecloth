"""SF6. Native Houdini SOPs only. Kinematic compression and separate free band trials."""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import hou
import numpy as np
from cylinder import CORE, COUNT, FRAMES, LOAD, SPAN, R, cuff, model, profile, radius


def acquire(node, index=0):
    g = node.geometryAtFrame(hou.frame(), output_index=index)
    if g is None or node.errors():
        raise RuntimeError((node.path(), node.errors()))
    for msg in node.warnings():
        if msg not in warnings:
            warnings.add(msg)
            print("warning", node.path(), msg, flush=True)
    return g


def node(kind, name, params=None, inputs=()):
    op = obj.createNode(kind, name)
    if params:
        op.setParms(params)
        config[name] = params
    for j, (src, idx) in enumerate(inputs):
        op.setInput(j, src, idx)
    return op


def code(name, script, inputs=()):
    op = node("python", name, inputs=inputs)
    op.parm("python").set("g=hou.pwd().geometry()\n" + script)
    return op


def geometry(p, tri, locked, tet=None):
    geo = hou.Geometry()
    pts = geo.createPoints(p.tolist())
    if tet is not None:
        # Houdini uses the opposite winding convention.
        for i, j, k, l in tet:
            geo.createTetrahedronInPlace(pts[i], pts[k], pts[j], pts[l])
        assert min(t.intrinsicValue("measuredvolume") for t in geo.prims()) > 0
    poly = geo.createPolygons(tri[:, ::-1].tolist())
    geo.createPrimGroup("surface_triangles").add(poly)
    geo.createPointGroup("fixed").add([pts[i] for i in np.flatnonzero(locked)])
    return geo


def constraints(source, name, params):
    return node("vellumconstraints", name, params, [(source, 0)])


def solve(case, frames):
    engine, variant = case.split("_")
    assert engine in ("volume", "pressure", "otis")
    assert variant in (
        "high",
        "low",
        "driven",
        "contact",
        "local",
        "damped",
        "inward",
        "elastic",
        "rigid",
        "soft",
        "locked",
        "tight",
        "control",
    )
    pressure = engine == "pressure"
    otis = engine == "otis"
    driven = variant in ("driven", "contact", "local", "damped", "inward")
    free = driven or variant in ("elastic", "rigid", "tight", "control", "soft", "locked")
    solid = variant in ("rigid", "control", "locked")
    high = variant != "low"
    p, t, ids, tri = model()
    rest = p[ids] if pressure else p
    nn = len(rest)
    fixed = (radius(rest) < CORE + 1e-6) | (abs(rest[:, 1]) > 0.07999)
    loaded = (radius(rest) > R - 1e-6) & (abs(rest[:, 1]) < SPAN + 1e-6)
    if not free:
        fixed |= loaded
    if solid:
        fixed[:] = True
    if variant == "local":
        fixed |= abs(rest[:, 1]) >= 0.04799
    hou.session.skin = geometry(rest, tri if pressure else ids[tri], fixed, None if pressure else t)
    src = code("annulus", "g.merge(hou.session.skin)")
    base = {
        "domass": "calcvarying",
        "density": 10.0 if pressure else 1000.0,
        "dothickness": "on",
        "thickness": 0.0006,
        "pingroup": "fixed",
        "pintype": "hard",
        "pinrotation": "none",
        "matchanimation": 1,
        "stretchdampingratio": 0.025,
    }
    if pressure:
        base.update(
            constrainttype="cloth",
            stretchstiffness=1.0,
            stretchstiffnessexp="2",
            bendstiffness=1.0,
            bendstiffnessexp="-4",
            benddampingratio=0.02,
        )
    else:
        base.update(
            constrainttype="tetstretch",
            linear="normarap",
            preservevol=int(high),
            stretchstiffness=1.0,
            stretchstiffnessexp="4",
        )
    if variant in ("soft", "locked"):
        base["stretchstiffnessexp"] = "1"
    if variant == "damped":
        base["stretchdampingratio"] = 0.2
    tissue = constraints(src, "tissue", base)
    if pressure:
        params = {
            "constrainttype": "pressure",
            "piecemode": "connectivity",
            "stretchstiffness": 1.0,
            "stretchstiffnessexp": "9" if high else "6",
            "stretchdampingratio": 0.01,
        }
        tissue = node("vellumconstraints", "volume", params, [(tissue, 0), (tissue, 1)])
    if not pressure:
        tissue = node(
            "vellumconstraints",
            "anchor",
            {
                "constrainttype": "pin",
                "grouptype": "points",
                "group": "fixed",
                "pintype": "hard",
                "pinrotation": "none",
                "matchanimation": 1,
            },
            [(tissue, 0), (tissue, 1)],
        )
    geo, cons = (tissue, 0), (tissue, 1)
    drive = np.zeros_like(rest)
    if not free:
        drive[loaded] = -rest[loaded] * [LOAD / R, 0, LOAD / R]
    if driven:
        band, faces = cuff(0.049)
        if variant == "inward":
            faces = faces[:, ::-1]
        hou.session.band = geometry(band, faces, np.ones(len(band), bool))
        fabric = constraints(
            code("band_rest", "g.merge(hou.session.band)"),
            "tool",
            {
                "constrainttype": "pin",
                "grouptype": "points",
                "group": "fixed",
                "pintype": "hard",
                "pinrotation": "none",
                "matchanimation": 1,
                "dothickness": "on",
                "thickness": 0.0007,
                "domass": "on",
                "mass": 0.001,
            },
        )
    elif free:
        band, faces = cuff(0.036)
        hou.session.band = geometry(band, faces, np.zeros(len(band), bool))
        fabric = constraints(
            code("band_rest", "g.merge(hou.session.band)"),
            "cloth",
            {
                "constrainttype": "cloth",
                "domass": "calcvarying",
                "density": 0.35,
                "dothickness": "on",
                "thickness": 0.0007,
                "stretchstiffness": 1.0,
                "stretchstiffnessexp": "4" if variant in ("tight", "control") else "3",
                "stretchdampingratio": 0.025,
                "bendstiffness": 1.0,
                "bendstiffnessexp": "-4",
                "benddampingratio": 0.02,
            },
        )
    if free:
        geo = node("merge", "combined", inputs=[geo, (fabric, 0)]), 0
        cons = node("merge", "combined_constraints", inputs=[cons, (fabric, 1)]), 0
        rest = np.vstack([rest, cuff(0.049)[0]])
        drive = np.zeros_like(rest)
        if driven:
            drive[nn:] = cuff(0.0393)[0] - rest[nn:]
    hou.session.start = rest.astype("f")
    hou.session.motion = drive.astype("f")
    hou.session.profile = profile
    animated = code(
        "target",
        """
s=hou.session
x=s.start+s.motion*float(s.profile(hou.frame()-1))
g.setPointFloatAttribValuesFromString('P',x.astype('f').tobytes())
""",
        [geo],
    )
    cg = acquire(*cons)
    counts = Counter(r.attribValue("type") for r in cg.prims())
    print(case, counts, flush=True)
    if not pressure:
        print("attributes", [v.name() for v in cg.primAttribs()], flush=True)
    g = acquire(animated)
    mass = np.array(g.pointFloatAttribValues("mass"))
    print("mass", mass.sum(), mass[:nn][fixed].max(), (mass[:nn] > 0).sum(), np.sum(~fixed), flush=True)
    assert np.all(mass[:nn][fixed] == 0) and np.all(mass[:nn][~fixed] > 0)
    if driven:
        assert (mass[nn:] == 0).all()
    settings = {"simulationtype": "dynamic", "gravityy": 0.0, "veldamping": 0.5}
    if otis:
        settings.update(substeps=12, iter=10, selfcol=int(driven))
        if variant == "contact":
            settings.update(kcol=1e6, colfreq=1.0, substeps=20)
    else:
        settings.update(
            solvermode="full",
            substeps=3,
            niter=40,
            enablecollisions=int(free),
            doselfcollisions=int(free),
            winddrag=0.0,
            oclgraphcolor=1,
            oclneighborsearch=1,
        )
    op = node("otissolver" if otis else "vellumsolver", "solve", settings, [(animated, 0), cons])

    def audit_edges(c):
        refs = []
        for prim in c.prims():
            if prim.attribValue("type") != "distance":
                continue
            i, j = [v.point().number() - nn for v in prim.vertices()]
            if min(i, j) >= 0:
                refs.append((np.linalg.norm(band[i] - band[j]), prim.attribValue("restlength")))
        assert len(refs) == 312
        expected, actual = np.asarray(refs).T
        np.testing.assert_allclose(actual, expected, atol=1e-7, rtol=0)

    path = []
    clock = time.monotonic()
    with open("progress.jsonl", "x") as fp:
        for i in range(frames):
            hou.setFrame(i + 1)
            out = acquire(op)
            if free and not driven and i in (0, frames - 1):
                audit_edges(acquire(op, 1))
            x = np.array(out.pointFloatAttribValues("P")).reshape(-1, 3)
            assert x.shape == rest.shape and np.isfinite(x).all()
            pinerr = (
                np.linalg.norm((x[:nn] - rest[:nn] - drive[:nn] * profile(i))[fixed], axis=1).max()
                * 1000
            )
            if driven:
                pinerr = max(
                    pinerr,
                    np.linalg.norm(x[nn:] - rest[nn:] - drive[nn:] * profile(i), axis=1).max() * 1000,
                )
            r = radius(x[:COUNT]) * 1000
            row = {"i": i, "min": float(r.min()), "max": float(r.max()), "pin": float(pinerr)}
            print(json.dumps(row), file=fp, flush=True)
            if i in (0, 1, 12, 24, 44, 60, 105):
                print(row, flush=True)
            assert pinerr < 0.01
            path.append(x.astype("f"))
    audit = {
        "case": case,
        "frames": frames,
        "sop": op.type().name(),
        "settings": config,
        "counts": counts,
        "warnings": sorted(warnings),
        "mass_g": mass.sum() * 1000,
        "elapsed": time.monotonic() - clock,
    }
    np.savez(
        "trajectory.npz",
        positions=path,
        surface=np.arange(nn) if pressure else ids,
        tri=tri,
        tets=np.empty((0, 4), "i") if pressure else t,
        nskin=nn,
    )
    Path("audit.json").write_text(json.dumps(audit, indent=2) + "\n")


config = {}
warnings = set()
if __name__ == "__main__":
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.setFps(60)
    hou.playbar.setFrameRange(1, FRAMES)
    hou.setFrame(1)
    obj = hou.node("/obj").createNode("geo", "sf6", run_init_scripts=False)
    solve(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else FRAMES)
