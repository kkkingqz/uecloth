"""Two disjoint inputs to one Vellum solve. No cross-layer constraints."""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import hou
import numpy as np
from rig import STEPS, R, band, dome, pose

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CuffCompression"))
import solve as sf
from solve import acquire, code, constraints, geometry, node


def run(case):
    options = {
        "stretch": 1.16,
        "static": 2.0,
        "dynamic": 0.1,
        "gravity": 0.0,
        "k": 10.0,
        "bend": -4,
        "shallow": False,
        "tet": False,
        "still": False,
        "friction": True,
        "substeps": 3,
    }
    changes = {
        "normal": {},
        "none": {"friction": False},
        "still": {"still": True},
        "low": {"static": 0.3},
        "high": {"static": 8.0},
        "dynamic": {"dynamic": 0.9},
        "slack": {"stretch": 0.90},
        "tight": {"stretch": 1.40},
        "gravity": {"static": 8.0, "gravity": -9.81},
        "gravity_still": {"static": 8.0, "gravity": -9.81, "still": True},
        "shallow": {"shallow": True},
        "stiff": {"k": 100.0},
        "flex": {"k": 1.0, "bend": -5},
        "volume": {"tet": True, "k": 1000.0, "static": 8.0},
        "repeat": {"static": 8.0},
        "fine": {"static": 8.0, "substeps": 6},
        "yielding": {"static": 8.0, "k": 1.0, "bend": -5},
        "strong": {"static": 24.0},
        "medium_wrap": {"static": 8.0, "stretch": 1.03},
        "high_tight": {"static": 8.0, "stretch": 1.4},
        "high_dynamic": {"static": 8.0, "dynamic": 0.9},
        "high_shallow": {"static": 8.0, "shallow": True},
    }
    for name, extra in [
        ("yield_none", {"friction": False}),
        ("yield_weight", {"gravity": -9.81}),
        ("yield_weight_still", {"gravity": -9.81, "still": True}),
        ("light", {"gravity": -9.81, "density": 0.1}),
        ("light_still", {"gravity": -9.81, "density": 0.1, "still": True}),
        ("yield_repeat", {}),
        ("yield_fine", {"substeps": 6}),
        ("yield_shallow", {"shallow": True}),
    ]:
        changes[name] = {**changes["yielding"], **extra}
    options.update(changes[case])
    run_layers(case, options, STEPS, dome(), band(options["stretch"], R), pose, 1250, "sf62")


def run_layers(case, cfg, steps, body, strip, motion, edge_count, name, anchor=1e-8):
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.setFps(60)
    hou.playbar.setFrameRange(1, steps)
    hou.setFrame(1)
    sf.obj = hou.node("/obj").createNode("geo", name, run_init_scripts=False)
    p, t, s, faces = body
    tet = cfg["tet"]
    skin = p if tet else p[s]
    fixed = skin[:, 2] <= (0.040 if cfg["shallow"] else anchor)
    hou.session.skin = geometry(skin, s[faces] if tet else faces, fixed, t if tet else None)
    common = {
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
    mat = dict(
        common,
        density=1000.0 if tet else cfg.get("density", 2.0),
        thickness=0.00085,
        stretchstiffnessexp=str(int(np.log10(cfg["k"]))),
        bendstiffnessexp=str(cfg["bend"]),
    )
    if tet:
        mat.update(constrainttype="tetstretch", linear="normarap", preservevol=1)
    else:
        mat.update(constrainttype="cloth")
    tissue = constraints(code("rest_shell", "g.merge(hou.session.skin)"), "tissue", mat)
    extra = (
        {
            "constrainttype": "pin",
            "grouptype": "points",
            "group": "fixed",
            "pintype": "hard",
            "pinrotation": "none",
            "matchanimation": 1,
        }
        if tet
        else {
            "constrainttype": "pressure",
            "piecemode": "connectivity",
            "stretchstiffness": 1.0,
            "stretchstiffnessexp": "9",
            "stretchdampingratio": 0.01,
        }
    )
    tissue = node("vellumconstraints", "support", extra, [(tissue, 0), (tissue, 1)])
    start, rest, tri, edges = strip
    hou.session.band = geometry(rest, tri, edges)
    cloth = constraints(
        code("rest_band", "g.merge(hou.session.band)"),
        "textile",
        dict(
            common,
            constrainttype="cloth",
            density=0.3,
            thickness=0.00085,
            stretchstiffnessexp=str(cfg.get("fabric_exp", 3)),
        ),
    )
    geom = node("merge", "layers", inputs=[(tissue, 0), (cloth, 0)])
    cons = node("merge", "constraints", inputs=[(tissue, 1), (cloth, 1)])

    def target(i):
        return np.vstack([skin, motion(start, edges, i, cfg["still"])]).astype("f")

    hou.session.target = target
    anim = code(
        "drive_edges",
        "g.setPointFloatAttribValuesFromString('P',hou.session.target(hou.frame()-1).tobytes())",
        [(geom, 0)],
    )
    parms = {
        "solvermode": "full",
        "simulationtype": "dynamic",
        "substeps": cfg["substeps"],
        "niter": cfg.get("iterations", 45),
        "gravityy": cfg["gravity"],
        "veldamping": 0.5,
        "enablecollisions": 1,
        "doselfcollisions": 1,
        "collisionsiter": 6,
        "postcollisioniter": 2,
        "friction": 1,
        "selffriction": int(cfg["friction"]),
        "static_threshold": cfg["static"],
        "dynamic_scale": cfg["dynamic"],
        "winddrag": 0.0,
        "oclgraphcolor": 1,
        "oclneighborsearch": 1,
    }
    op = node("vellumsolver", "solve", parms, [(anim, 0), (cons, 0)])
    locked = np.r_[fixed, edges]
    mass = np.array(acquire(anim).pointFloatAttribValues("mass"))
    assert (mass[locked] == 0).all() and (mass[~locked] > 0).all()
    n = len(skin)

    def audit(g):
        groups = Counter()
        lengths = []
        for k in g.prims():
            typ = k.attribValue("type")
            groups[typ] += 1
            ids = [v.point().number() - n for v in k.vertices()]
            if not ids:
                continue
            assert min(ids) >= 0 or max(ids) < 0
            if min(ids) >= 0 and typ == "distance":
                i, j = ids
                lengths.append([np.linalg.norm(rest[i] - rest[j]), k.attribValue("restlength")])
        assert groups["pressure"] == int(not tet) and groups["pin"] == 0
        assert len(lengths) == edge_count
        np.testing.assert_allclose(*np.array(lengths).T, atol=1e-7, rtol=0)
        return groups

    counts = audit(acquire(cons))
    print(case, counts, flush=True)
    clock = time.monotonic()
    positions = []
    with open("progress.jsonl", "x") as f:
        for i in range(steps):
            hou.setFrame(i + 1)
            xyz = np.array(acquire(op).pointFloatAttribValues("P")).reshape(-1, 3)
            if i in (0, steps - 1):
                assert counts == audit(acquire(op, 1))
            if not i:
                np.testing.assert_array_equal(xyz, target(i))
            assert (
                np.isfinite(xyz).all()
                and np.linalg.norm(xyz[locked] - target(i)[locked], axis=1).max() < 1e-5
            )
            positions.append(xyz)
            print(
                json.dumps(
                    [i, *list(xyz[skin[:, 2].argmax()] * 1000), *list(xyz[n + len(start) // 2] * 1000)]
                ),
                file=f,
                flush=True,
            )
    np.savez(
        "trajectory.npz",
        positions=positions,
        nskin=n,
        surface=s if tet else np.arange(n),
        tri=tri,
        faces=faces,
        fixed=fixed,
        mass=mass,
    )
    Path("audit.json").write_text(
        json.dumps(
            {
                "case": case,
                "options": cfg,
                "settings": sf.config,
                "counts": counts,
                "warnings": sorted(sf.warnings),
                "elapsed": time.monotonic() - clock,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    run(sys.argv[1])
