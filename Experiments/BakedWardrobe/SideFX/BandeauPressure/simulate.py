"""SF6.1. Paired Vellum pressure and cloth trials on stationary Anny S."""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import hou
import numpy as np
from model import END, inputs, target

here = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(here / "CuffCompression"), str(here / "ChestResponse")]
import solve as sf
from response import close_patch, patch_ids
from solve import acquire, code, constraints, geometry, node


def yup(x):
    return (x[..., [0, 2, 1]] * [1, 1, -1]).astype("f")


def experiment(data, case):
    variant = case
    case = case.removeprefix("top_").removeprefix("sling_")
    strong = case.startswith("firm_")
    case = case.removeprefix("firm_")
    loaded = case.startswith("mass_")
    case = case.removeprefix("mass_")
    assert case in [
        "shallow",
        "floating",
        "bare",
        "zero",
        "zoned",
        "uniform",
        "rigid",
        "slide",
        "grip",
        "grip_still",
        "grip_repeat",
        "weightless",
        "vent",
        "still",
        "repeat",
        "bare_vent",
        "bare_uniform",
        "bare_floating",
        "heavy",
        "bare_heavy",
        "thin",
    ]
    float_core = case in ("floating", "bare_floating", "heavy", "bare_heavy", "thin") or (
        strong and case not in ("uniform", "zoned", "rigid", "bare_uniform", "bare")
    )
    heavy = loaded or case in ("heavy", "bare_heavy")
    dressed = not case.startswith(("bare", "zero"))
    rigid = case == "rigid"
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.setFps(60)
    hou.playbar.setFrameRange(1, END + 1)
    hou.setFrame(1)
    sf.obj = hou.node("/obj").createNode("geo", "sf61", run_init_scripts=False)
    ids, local, free, exterior = patch_ids(data)
    p = data["body"][0]
    cap, faces = close_patch(yup(p[None, ids]), local, free)
    initial = cap[0]
    fixed = np.r_[~free, True]
    if rigid:
        fixed[:] = True
    x, z, front = initial.T
    lobe = (front > 0.150) & (abs(x) > 0.027) & (abs(x) < 0.143) & (z > 0.201) & (z < 0.334) & ~fixed
    moving = lobe.copy()
    if case in ("uniform", "bare_uniform"):
        moving[:] = False
    skin = geometry(initial, faces, fixed)
    skin.addAttrib(hou.attribType.Point, "collisionignore", "")
    skin.setPointStringAttribValues("collisionignore", ("external",) * len(initial))
    hou.session.skin = skin
    common = {
        "constrainttype": "cloth",
        "domass": "calcvarying",
        "dothickness": "on",
        "pingroup": "fixed",
        "pintype": "hard",
        "pinrotation": "none",
        "matchanimation": 1,
        "stretchstiffness": 1.0,
        "stretchdampingratio": 0.025,
        "bendstiffness": 1.0,
        "bendstiffnessexp": "-4",
        "benddampingratio": 0.02,
    }
    last = constraints(
        code("chest", "g.merge(hou.session.skin)"),
        "membrane",
        dict(
            common,
            density=4.0 if heavy else 0.75,
            thickness=0.0005,
            stretchstiffnessexp="1",
            bendstiffnessexp="-6" if case == "thin" else "-4",
        ),
    )
    for name, mask, k in [("mobile", moving, "0"), ("support", ~moving & ~fixed, "1")]:
        if not mask.any() or (float_core and name == "mobile"):
            continue
        skin.createPointGroup(name).add([skin.point(int(i)) for i in np.flatnonzero(mask)])
        last = node(
            "vellumconstraints",
            name,
            {
                "constrainttype": "pin",
                "grouptype": "points",
                "group": name,
                "pintype": "soft",
                "pinrotation": "none",
                "matchanimation": 1,
                "stretchstiffness": 1.0,
                "stretchstiffnessexp": k,
                "stretchdampingratio": 0.2,
            },
            [(last, 0), (last, 1)],
        )
    pressure = case not in ("vent", "bare_vent", "rigid")
    if pressure:
        last = node(
            "vellumconstraints",
            "pressure",
            {
                "constrainttype": "pressure",
                "piecemode": "connectivity",
                "stretchstiffness": 1.0,
                "stretchstiffnessexp": "9",
                "stretchdampingratio": 0.01,
            },
            [(last, 0), (last, 1)],
        )
    geo, con = (last, 0), (last, 1)
    start, rest, tri, grip, press = inputs(data["body"], variant)
    n = len(initial)
    if dressed:
        hou.session.band = geometry(yup(rest), tri, grip)
        fabric = constraints(
            code("band", "g.merge(hou.session.band)"),
            "fabric",
            dict(common, density=0.35, thickness=0.0008, stretchstiffnessexp="4" if strong else "3"),
        )
        geo = node("merge", "layers", inputs=[geo, (fabric, 0)]), 0
        con = node("merge", "constraints", inputs=[con, (fabric, 1)]), 0
        fixed = np.r_[fixed, grip]

    def pose(t):
        if not dressed:
            return initial
        return np.vstack(
            [initial, yup(target(start, grip, min(30, t) if case.endswith("still") else t, press))]
        )

    hou.session.pose = pose
    anim = code(
        "seams",
        "g.setPointFloatAttribValuesFromString('P',hou.session.pose(hou.frame()-1).tobytes())",
        [geo],
    )
    ext = p[exterior]
    region = (
        (ext[:, :, 2].max(1) > 0.06) & (ext[:, :, 2].min(1) < 0.42) & (abs(ext[:, :, 0]).min(1) < 0.23)
    )
    hou.session.torso = geometry(yup(p), exterior[region], np.zeros(len(p), bool))
    collider = code("torso", "g.merge(hou.session.torso)")
    mu = 0.95 if case.startswith("grip") else 0.30
    settings = {
        "solvermode": "full",
        "simulationtype": "dynamic",
        "substeps": 3,
        "niter": 45,
        "gravityy": 0.0 if case in ("zero", "weightless") else -9.81,
        "veldamping": 0.5,
        "enablecollisions": 1,
        "doselfcollisions": 1,
        "collisionsiter": 6,
        "postcollisioniter": 2,
        "friction": 1,
        "selffriction": int(case != "slide"),
        "static_threshold": mu,
        "dynamic_scale": mu,
        "winddrag": 0.0,
        "oclgraphcolor": 1,
        "oclneighborsearch": 1,
    }
    op = node("vellumsolver", "solve", settings, [(anim, 0), con, (collider, 0)])
    mass = np.array(acquire(anim).pointFloatAttribValues("mass"))
    assert np.all(mass[fixed] == 0) and np.all(mass[~fixed] > 0)
    cons = acquire(*con)
    counts = Counter(k.attribValue("type") for k in cons.prims())
    pins = Counter(
        str(k.attribValue("stiffness")) for k in cons.prims() if k.attribValue("type") == "pin"
    )
    print(counts, pins, mass.sum(), flush=True)
    assert counts["pressure"] == int(pressure) and counts["pin"] == int(
        (~fixed[:n]).sum() - (moving.sum() if float_core else 0)
    )

    def audit(c):
        edges = []
        for k in c.prims():
            if k.attribValue("type") == "distance":
                i, j = [v.point().number() - n for v in k.vertices()]
                if min(i, j) >= 0:
                    edges.append((k.attribValue("restlength"), np.linalg.norm(rest[i] - rest[j])))
        assert len(edges) == 1824
        np.testing.assert_allclose(*np.array(edges).T, atol=1e-7, rtol=0)

    clock = time.monotonic()
    positions = []
    with open("progress.jsonl", "x") as f:
        for i in range(END + 1):
            hou.setFrame(i + 1)
            x = np.array(acquire(op).pointFloatAttribValues("P")).reshape(-1, 3)
            if dressed and i in (0, END):
                audit(acquire(op, 1))
            if not i:
                np.testing.assert_array_equal(x, pose(i))
            err = np.linalg.norm(x[fixed] - pose(i)[fixed], axis=1).max()
            assert np.isfinite(x).all() and err < 1e-5, err
            positions.append(x[:, [0, 2, 1]] * [1, -1, 1])
            print(
                json.dumps(
                    {
                        "i": i,
                        "err": err,
                        "mean": ((x[:n] - initial)[lobe].mean(0) * 1000).tolist() if not rigid else [],
                    }
                ),
                file=f,
                flush=True,
            )
    np.savez(
        "trajectory.npz",
        positions=positions,
        ids=ids,
        faces=faces,
        free=free,
        tri=tri,
        lobe=lobe,
        mass=mass,
    )
    Path("audit.json").write_text(
        json.dumps(
            {
                "case": variant,
                "settings": sf.config,
                "warnings": sorted(sf.warnings),
                "counts": counts,
                "pins": pins,
                "elapsed": time.monotonic() - clock,
            },
            indent=2,
        )
    )


experiment(dict(np.load(sys.argv[1])), sys.argv[2])
