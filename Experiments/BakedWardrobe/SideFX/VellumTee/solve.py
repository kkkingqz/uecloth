"""SF4. P1.3 rest and stretched start enter the stock Vellum Full SOP separately."""

import json
import resource
import sys
import time
from pathlib import Path

import hou
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Exchange"))
from scene import guard, output


def positions(g):
    return np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype="f").reshape(-1, 3)


def mesh(x, tri, uv=None):
    g = hou.Geometry()
    g.createPoints(x.tolist())
    g.createPolygons(tri[:, ::-1].tolist())
    if uv is not None:
        g.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
        tex = np.zeros((*uv.shape[:2], 3), dtype="f")
        tex[:, :, :2] = uv[:, ::-1]
        g.setVertexFloatAttribValuesFromString("uv", tex.tobytes())
    return g


def sop(name, code, source=None, index=0):
    n = obj.createNode("python", name)
    if source is not None:
        n.setInput(0, source, index)
    n.parm("python").set("g=hou.pwd().geometry()\n" + code)
    return n


def get(n):
    g = n.geometry()
    if n.errors() or g is None:
        raise RuntimeError((n.path(), n.errors(), n.warnings()))
    if n.warnings():
        print(n.warnings(), flush=True)
    return g


def y_up(p):
    return np.ascontiguousarray(p[..., [0, 2, 1]] * [1.0, 1.0, -1.0], dtype="f")


guard("start")
root = Path.cwd()
p0, src = map(Path, sys.argv[1:3])
data = dict(np.load(src / "input.npz"))
trial = sys.argv[sys.argv.index("--diagnose") + 1] if "--diagnose" in sys.argv else None
if trial:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "TeeTransmission"))
    from variants import offset

    delta = offset(data["body"], trial)
    np.save("collider_delta_m.npy", delta)
    data["body"] += delta

pattern = dict(np.load(p0 / "patterns/G1.npz"))
np.testing.assert_array_equal(pattern["faces"], data["tri"])
dense = "--dense" in sys.argv
if dense:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Style3DTee"))
    from subdivide import split

    data, pattern = split(data, pattern)
    assert data["rest"].shape == (6263, 3) and data["tri"].shape == (12124, 3)
tri = data["tri"]
uv = pattern["rest_uv_cm"].astype(float) * 0.01
rest, start, body = map(y_up, (data["rest"], data["start"], data["body"]))
hou.hipFile.clear(suppress_save_prompt=True)
hou.setFps(60)
hou.playbar.setFrameRange(1, 211)
hou.setFrame(1)
obj = hou.node("/obj").createNode("geo", "sf4", run_init_scripts=False)
hou.session.tee = mesh(rest, tri, uv)
hou.session.start_pos = start.tobytes()
hou.session.body_mesh = mesh(body[0], data["faces"])
hou.session.poses = body
shirt = sop("rest_shape", "g.merge(hou.session.tee)")
collider = sop(
    "posed_body",
    """
g.merge(hou.session.body_mesh)
t=max(0.,min(180.,hou.frame()-31.))
i=min(int(t),179)
p=hou.session.poses
g.setPointFloatAttribValuesFromString('P',(p[i]+(t-i)*(p[i+1]-p[i])).astype('f').tobytes())
""",
)
con = obj.createNode("vellumconstraints")
material = {
    "constrainttype": "cloth",
    "stretchtype": "distance",
    "bendtype": "angle",
    "domass": "calcvarying",
    "density": 0.17,
    "dothickness": "on",
    "thickness": 0.0015,
    "stretchstiffness": 1.0,
    "stretchstiffnessexp": "6" if trial == "stiff" else "4",
    "stretchdampingratio": 0.001,
    "bendstiffness": 1.0,
    "bendstiffnessexp": "-4",
    "benddampingratio": 0.01,
}
if "--woven" in sys.argv:
    assert "--lift" in sys.argv and not trial
    material["stretchstiffnessexp"] = "9"
con.setParms(material)
con.setInput(0, shirt)
placed = sop("placement", "g.setPointFloatAttribValuesFromString('P',hou.session.start_pos)", con)
constraints = sop(
    "constraints_at_start", "g.setPointFloatAttribValuesFromString('P',hou.session.start_pos)", con, 1
)
sol = obj.createNode("vellumsolver")
solver = {
    "solvermode": "full",
    "simulationtype": "dynamic",
    "substeps": 4,
    "niter": 80,
    "gravityy": -9.81,
    "enablecollisions": 1,
    "doselfcollisions": 1,
    "collisionsiter": 10,
    "postcollisioniter": 3,
    "friction": 1,
    "static_threshold": 0.30,
    "dynamic_scale": 0.30,
    "selffriction": 1,
    "thickness": 0.0015,
    "oclgraphcolor": 1,
    "oclneighborsearch": 1,
    "winddrag": 0.1,
    "veldamping": 0.0,
}
if "--slide" in sys.argv:
    solver["friction"] = 0
lift = "--lift" in sys.argv
if lift:
    mode = sys.argv[-2]
    solver.update(
        friction=int(not mode.startswith("slick")),
        static_threshold=2.0,
        dynamic_scale=0.9,
        selffriction=int(not mode.startswith("slick")),
        substeps=6 if "six" in mode else 3,
        niter=45,
        veldamping=0.5,
    )
    hou.playbar.setFrameRange(1, int(sys.argv[-1]))
if "--iterations" in sys.argv:
    assert "--woven" in sys.argv
    solver["niter"] = int(sys.argv[sys.argv.index("--iterations") + 1])
sol.setParms(solver)
for i, n in enumerate((placed, constraints, collider)):
    sol.setInput(i, n)
np.testing.assert_array_equal(positions(get(placed)), start)
c = get(constraints)
np.testing.assert_array_equal(positions(c), start)
edges = np.array(
    [
        [v.point().number() for v in p.vertices()]
        for p in c.prims()
        if p.attribValue("type") == "distance"
    ]
)
idx = np.array([p.attribValue("type") for p in c.prims()])
expected_counts = (18389, 17983, 36372) if dense else (4648, 4445, 9093)
assert (len(edges), (idx == "bend").sum(), len(idx)) == expected_counts


def keys(geometry):
    return [
        (p.attribValue("type"), tuple(sorted(v.point().number() for v in p.vertices())))
        for p in geometry.prims()
    ]


order = {key: i for i, key in enumerate(keys(c))}
assert len(order) == len(idx)
values = np.asarray(c.primFloatAttribValues("restlength"))
assert np.isfinite(values).all()


def edge_length(p):
    return np.linalg.norm(p[edges[:, 0]] - p[edges[:, 1]], axis=1)


expected = edge_length(data["rest"])
actual = values[idx == "distance"]
np.testing.assert_allclose(actual, expected, atol=1e-7, rtol=0.0)
table = {tuple(sorted(pair)): v for pair, v in zip(edges, actual)}
local = np.array([[table[tuple(sorted((p[i - 1], p[i])))] for i in range(3)] for p in tri])
diff = abs(local - np.linalg.norm(uv - np.roll(uv, 1, axis=1), axis=-1)) * 1000
audit = {
    "material": material,
    "solver": solver,
    "rest_max_mm": abs(actual - expected).max() * 1000,
    "start_diff_mm": abs(actual - edge_length(data["start"])).max() * 1000,
    "local_uv_max_mm": diff.max(),
    "local_uv_p95_mm": np.percentile(diff, 95),
    "mass_g": sum(get(placed).pointFloatAttribValues("mass")) * 1000,
    "constraints": len(values),
    "distance": len(edges),
    "bend": len(values) - len(edges),
}
print(audit, flush=True)
if "--chest" in sys.argv:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ChestResponse"))
    from response import run

    run(
        sys.argv[-2],
        int(sys.argv[-1]),
        obj=obj,
        sol=sol,
        placed=placed,
        constraints=constraints,
        data=data,
        body=body,
        mesh=mesh,
        sop=sop,
        get=get,
        positions=positions,
        start=start,
        audit=audit,
        template=np.load(src.parent / "S/input.npz") if lift else None,
    )
    sys.exit(0)
(root / "bgeo").mkdir()
positions_m = []
clock = time.monotonic()
cook = 0.0
with open("progress.jsonl", "x") as fp:
    for i in range(121 if trial else 211):
        start_time = time.monotonic()
        hou.setFrame(i + 1)
        g = get(sol)
        x = positions(g)
        cook += time.monotonic() - start_time
        assert x.shape == start.shape and np.isfinite(x).all()
        np.testing.assert_array_equal(positions(get(collider)), body[max(0, i - 30)])
        if i in (0, 30, 120, 210) or (trial and i in (45, 72, 90, 99)):
            if i == 0:
                np.testing.assert_array_equal(start, x)
            c2 = sol.geometryAtFrame(i + 1, output_index=1)
            indices = np.array([order[key] for key in keys(c2)])
            np.testing.assert_array_equal(np.sort(indices), np.arange(len(values)))
            if trial and i:
                stress = np.array(c2.primFloatAttribValues("stress"))
                stress = stress.reshape(len(indices), -1)[np.argsort(indices)][idx == "distance"]
                np.savez(root / f"stress-{i}.npz", edges=edges, stress=stress, rest=actual)
                print("stress", stress.shape, stress.min(), stress.max(), flush=True)
            for attr in ("restlength", "restlengthorig"):
                delta = abs(c2.primFloatAttribValues(attr) - values[indices])
                print(
                    i, attr, "reordered", sum(indices != np.arange(len(values))), delta.max(), flush=True
                )
                assert delta.max() < 1e-6
            np.testing.assert_array_equal(
                np.array([[v.point().number() for v in p.vertices()] for p in g.prims()]), tri[:, ::-1]
            )
            collision = positions(sol.geometryAtFrame(i + 1, output_index=2))
            body_error = np.linalg.norm(collision - body[max(0, i - 30)], axis=1).max()
            print("frame", i, "collision output error", body_error, flush=True)
            assert body_error < 1e-5
        positions_m.append(x[:, [0, 2, 1]] * np.array([1, -1, 1], dtype="f"))
        if not trial:
            g.saveToFile(str(root / "bgeo" / f"tee.{i + 1:03d}.bgeo.sc"))
        print(
            json.dumps(
                {"index": i, "t": time.time(), "max_m": float(np.linalg.norm(x - start, axis=1).max())}
            ),
            file=fp,
            flush=True,
        )
audit.update(cook_s=cook, loop_s=time.monotonic() - clock, frames=len(positions_m))
np.save("frames_m.npy", np.array(positions_m, dtype="f"))
np.save("shirt_cm.npy", np.array(positions_m, dtype="d") * 100)
if trial:
    audit["trial"] = trial
    (root / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    sys.exit(0)
cache = obj.createNode("file", "tee_cache")
cache.setParms({"filemode": "read", "file": str(root / "bgeo" / "tee.$F3.bgeo.sc")})
cache.setDisplayFlag(True)
cache.setRenderFlag(True)
rop = hou.node("/out").createNode("alembic", "tee")
rop.setParms({"use_sop_path": 1, "sop_path": cache.path(), "format": "ogawa", "save_attributes": 1})
clock = time.monotonic()
output(rop, root / "tee.abc", 1, 211)
audit.update(
    export_s=time.monotonic() - clock, rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
)
(root / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
