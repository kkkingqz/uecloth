"""One-way Vellum drape over the unmodified SF7 Studio exterior."""

import json
import os
import sys
from pathlib import Path

import hou
import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(d / "TissueMotion"), str(d / "MovingChambers")]
from simulate import acquire, animated, code, geometry, node, yup

# isort: split
import solve as sf
from scene import guard
from tracks import rig
from wardrobe import make_skirt

guard("studio")
hou.hipFile.clear(suppress_save_prompt=True)
hou.setFps(60)
hou.playbar.setFrameRange(1, 437)
hou.setFrame(1)
sf.obj = hou.node("/obj").createNode("geo", "studio_replay", run_init_scripts=False)
faces = np.fromfile("../triangles.u32", "<u4").reshape(-1, 3)
np.testing.assert_array_equal(faces, rig["faces"])
skin = np.memmap("../skin_mm.f32", "<f4", "r", shape=(437, 68558, 3))
v = yup(skin) * np.float32(0.001)
hou.session.collider = geometry(v[0], faces, np.zeros(len(v[0]), bool))
collision = animated("studio_skin", v, (code("closed_body", "g.merge(hou.session.collider)"), 0))
opened, tape, start, grip = make_skirt(0)
assert not grip.any()
mass = np.asarray(acquire(opened).pointFloatAttribValues("mass"))
assert np.all(mass > 0)
np.testing.assert_allclose(mass.sum() * 1000, 120.97554, atol=0.001)
hou.session.fixed_cons = acquire(tape).freeze()
fixed = code("fixed_rest", "g.merge(hou.session.fixed_cons)")
settings = json.loads((Path(os.environ["mp"]) / "direct/audit.json").read_text())["settings"]["solve"]
if Path.cwd().name == "substeps6":
    settings["substeps"] = 6
op = node("vellumsolver", "garment_sim", settings, [(opened, 0), (fixed, 0), (collision, 0)])
path = []
with open("edge.csv", "x") as fp:
    print("frame,top_z,perimeter", file=fp)
    for k in range(437):
        hou.setFrame(k + 1)
        out = acquire(op)
        vertices = np.frombuffer(out.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)
        assert vertices.shape == start.shape and np.isfinite(vertices).all()
        if k == 0:
            np.testing.assert_allclose(vertices, yup(start), atol=1e-7)
        if k % 30 == 0 or k in (347, 436):
            check = np.frombuffer(acquire(collision).pointFloatAttribValuesAsString("P"), "f").reshape(
                -1, 3
            )
            np.testing.assert_array_equal(check, v[k])
        path.append(vertices[:, [0, 2, 1]] * [1, -1, 1])
        ring = vertices[:104] * 1000
        print(
            k,
            ring[:, 1].mean(),
            np.linalg.norm(ring - np.roll(ring, 1, axis=0), axis=1).sum(),
            sep=",",
            file=fp,
            flush=True,
        )
np.savez("trajectory.npz", x=np.array(path, "f"))
Path("audit.json").write_text(
    json.dumps(
        {"settings": sf.config, "warnings": sorted(sf.warnings), "mass_g": mass.sum() * 1000}, indent=2
    )
)
guard("done")
