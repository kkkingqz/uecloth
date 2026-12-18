"""Use the unchanged SF7 tape pattern. Open the rows before turning on gravity."""

import os
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "TissueMotion"))
from diagnose import check, rig

src = Path(os.environ["P0"])
ref = np.load(Path(os.environ["CONTACT"]) / "tape/garment.npz")
rest = ref["rest"].reshape(26, 104, 3) * 1000
offset = float(rig["waist_z"] - np.load(src / "S/neutral.npz")["waist_z"]) * 10
data = np.load("targets.npz")
skin = data["p"][data["index"][0]].astype(float) * 1000
core = data["c"][data["index"][0]].astype(float) * 1000
assert str(rig["body_id"]) == Path.cwd().name
angle = np.arange(360) * np.pi / 180
axes = np.stack([np.cos(angle), np.sin(angle)])
opened = []
for ring in rest:
    # The pattern already carries its flare. Only displace a ray outwards for clearance.
    z = ring[0, 2] + offset
    band = skin[(abs(skin[:, 2] - z) < 9) & (abs(skin[:, 0]) < 255), :2]
    center = (band.min(0) + band.max(0)) / 2
    rays = ring[:, :2]
    bound = ((band - center) @ axes).max(0) + 6
    ratio = (bound / np.maximum(rays @ axes, 1e-8)).min(1)
    opened.append(np.column_stack([center + rays * np.maximum(1, ratio[:, None]), np.full(104, z)]))
v = np.ascontiguousarray(np.vstack(opened))
faces = np.ascontiguousarray(ref["f"], "i")
hits = check(skin[None], core[None], np.arange(len(skin), dtype="i"), skin[None], (v[None], faces))[0]
for name, x in (("rest", rest[0]), ("start", v[:104])):
    print(name, "belt mm", np.linalg.norm(x - np.roll(x, 1, axis=0), axis=1).sum())
print("contact, self", hits[5:7], "waist offset mm", offset)
assert not hits[5:7].any() and np.isfinite(v).all()
np.save("opened_skirt.npy", v * 0.001)
