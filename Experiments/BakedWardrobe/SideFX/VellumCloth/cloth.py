"""SF3. One independent Vellum Full solve, units in metres."""

import json
import os
import resource
import sys
import time
from pathlib import Path

import hou
import numpy as np

D = Path.cwd()

start = time.monotonic()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Exchange"))
from scene import guard, output

guard("start")


def node(kind, **params):
    n = obj.createNode(kind)
    n.setParms(params)
    settings[n.name()] = {"input": params, "evaluated": {k: n.parm(k).eval() for k in params}}
    return n


def get(n):
    g = n.geometry()
    if n.errors() or n.warnings() or g is None:
        raise RuntimeError((n.path(), n.errors(), n.warnings()))
    return g


def xyz(g):
    return np.array(g.pointFloatAttribValues("P")).reshape(-1, 3)


settings = {}
hou.hipFile.clear(suppress_save_prompt=True)
hou.setFps(60)
hou.playbar.setFrameRange(1, 100)
hou.setFrame(1)
obj = hou.node("/obj").createNode("geo", "sf3", run_init_scripts=False)
grid = node(
    "grid",
    type="poly",
    surftype="triangles",
    orient="zx",
    rows=21,
    cols=21,
    sizex=1.0,
    sizey=1.0,
    ty=0.45,
)
uv = obj.createNode("python", "material_coordinates")
uv.setInput(0, grid)
uv.parm("python").set("""
geo=hou.pwd().geometry()
attr=geo.addAttrib(hou.attribType.Vertex,'uv',(0.,0.,0.))
for prim in geo.prims():
    for v in prim.vertices():
        x,y,z=v.point().position()
        v.setAttribValue(attr,(x+.5,.5-z,0.))
""")
sphere = node("sphere", type="poly", freq=16, radx=0.25, rady=0.25, radz=0.25)
con = node(
    "vellumconstraints",
    constrainttype="cloth",
    stretchtype="distance",
    bendtype="angle",
    domass="calcuniform",
    density=0.2,
    dothickness="on",
    thickness=0.005,
    stretchstiffness=1.0,
    stretchstiffnessexp="8",
    stretchdampingratio=0.001,
    bendstiffness=1.0,
    bendstiffnessexp=sys.argv[1],
    benddampingratio=0.01,
)
con.setInput(0, uv)
con.setInput(2, sphere)
sol = node(
    "vellumsolver",
    solvermode="full",
    simulationtype="dynamic",
    substeps=3,
    niter=80,
    gravityy=-9.80665,
    enablecollisions=1,
    doselfcollisions=1,
    collisionsiter=10,
    postcollisioniter=3,
    friction=1,
    static_threshold=0.5,
    dynamic_scale=0.2,
    selffriction=1,
    thickness=0.005,
    oclgraphcolor=1,
    oclneighborsearch=1,
    winddrag=0.1,
    veldamping=0.0,
)
for i in range(3):
    sol.setInput(i, con, i)
g = get(con)
c = con.geometryAtFrame(1, output_index=1)
mass = np.array(g.pointFloatAttribValues("mass"))
thick = np.array(g.pointFloatAttribValues("pscale"))
assert np.allclose(thick, 0.005) and np.isclose(mass.sum(), 0.2)
for kind, num, stiff in [("distance", 1240, 1e8), ("bend", 1160, 10.0 ** int(sys.argv[1]))]:
    values = [p.attribValue("stiffness") for p in c.prims() if p.attribValue("type") == kind]
    assert len(values) == num and np.allclose(values, stiff), (kind, len(values))
    settings[kind] = {"count": num, "stiffness": values[0]}
assert np.allclose(np.linalg.norm(xyz(get(sphere)), axis=1), 0.25)
settings.update(
    version=hou.applicationVersionString(),
    python=sys.version.split()[0],
    fps=hou.fps(),
    total_mass=float(mass.sum()),
    pscale=thick[0],
    sphere_faces=len(get(sphere).prims()),
)
(D / "settings.json").write_text(json.dumps(settings, indent=2) + "\n")
(D / "bgeo").mkdir()
samples = []
t0 = time.monotonic()
cpu0 = time.process_time()
cook_s = 0.0
with open("progress.jsonl", "x") as progress:
    for frame in range(1, 101):
        before = time.monotonic()
        hou.setFrame(frame)
        g = get(sol)
        x = xyz(g)
        cook_s += time.monotonic() - before
        assert x.shape == (441, 3) and np.isfinite(x).all(), frame
        faces = np.array([[v.point().number() for v in p.vertices()] for p in g.prims()])
        tex = np.array([[v.attribValue("uv")[:2] for v in p.vertices()] for p in g.prims()])
        if frame == 1:
            tri, coords = faces, tex
            assert tri.shape == (800, 3) and np.isfinite(coords).all()
            np.testing.assert_allclose(x, xyz(get(grid)))
        else:
            np.testing.assert_array_equal(faces, tri)
            np.testing.assert_array_equal(tex, coords)
        samples.append(x)
        g.saveToFile(str(D / "bgeo" / f"cloth.{frame:03d}.bgeo.sc"))
        print(
            json.dumps(
                {
                    "frame": frame,
                    "wall": time.time(),
                    "cpu_s": time.process_time() - cpu0,
                    "min_r": np.linalg.norm(x, axis=1).min(),
                    "min_y": x[:, 1].min(),
                }
            ),
            file=progress,
            flush=True,
        )
t1 = time.monotonic()
cpu_s = time.process_time() - cpu0
maps = Path("/proc/self/maps").read_text()
libs = [
    name
    for name in ("libOpenCL.so", "libnvidia-opencl.so", "libcuda.so", "libintelocl.so")
    if name in maps
]
np.savez("reference.npz", points=samples, faces=tri, uv=coords)
cache = obj.createNode("file", "frozen")
cache.setParms({"filemode": "read", "file": str(D / "bgeo" / "cloth.$F3.bgeo.sc")})
cache.setDisplayFlag(True)
cache.setRenderFlag(True)
rop = hou.node("/out").createNode("alembic", "cloth")
rop.setParms({"use_sop_path": 1, "sop_path": cache.path(), "format": "ogawa", "save_attributes": 1})
t2 = time.monotonic()
output(rop, D / "cloth.abc", 1, 100)
info = {
    "pid": os.getpid(),
    "setup_s": t0 - start,
    "cook_s": cook_s,
    "loop_s": t1 - t0,
    "loop_cpu_s": cpu_s,
    "export_s": time.monotonic() - t2,
    "rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    "libraries": libs,
    "frames": len(samples),
}
print(info, flush=True)
(D / "solve.json").write_text(json.dumps(info, indent=2) + "\n")
