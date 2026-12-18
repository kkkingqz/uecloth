"""One-file Anny S viewer. All positions are in mm in the original SF7 world."""

import base64
import gzip
import json
import os
import sys
from pathlib import Path

import numpy as np
from surface import refine

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "RepeatedMotion"))
from sequence import rig, sequence

# isort: split
from drives import groups
from evaluate import monitor, read, reserve, schedule
from joints import arm_weights, knees

joints = Path(os.environ["JOINTS"])
names = list(rig["labels"])
heads = dict(zip(names, rig["bone_heads_cm"].astype(float) * 10))


def targets():
    p, c, m = sequence()
    # Storing only distinct poses removes repeated stance and reversed segments.
    _, idx, rev = np.unique(m, axis=0, return_index=True, return_inverse=True)
    rev = rev.reshape(-1)
    p0 = p[idx]
    c0 = c[idx]

    # Knee mapping takes the first pose as rest, including if the unique list is sorted.
    def patch(a):
        return knees(np.concatenate([a[:1], a[idx]]), np.concatenate([m[:1], m[idx]]))[1:]

    fixed = patch(p)
    core = patch(c)
    np.testing.assert_array_equal(fixed[rev], knees(p, m))
    np.testing.assert_array_equal(p0[rev], p)
    np.testing.assert_array_equal(c0[rev], c)
    return [v.astype(float) * 1000 for v in (p0, c0, fixed, core)], m, rev, schedule(p)[1]


def zones(ids):
    labels = [z.split(".")[0] for z in rig["zones"][1:]]
    raw = rig["region_weights"][ids, 1:].astype(float)
    w = np.column_stack([raw[:, np.array(labels) == name].sum(1) for name in groups])
    return w / np.maximum(w.sum(1, keepdims=True), 1e-9)


def frames(m):
    # Local XYZ, Z along limbs from distal to proximal. The knee profile follows the hinge.
    matrices = []
    for part in (*groups, "knee", "whole"):
        for side in (".L", ".R"):
            sign = 1 if side == ".L" else -1
            basis = np.eye(3)
            if part in ("calf", "thigh", "upperarm", "forearm"):
                proximal, distal = {
                    "thigh": ("upperleg01", "lowerleg01"),
                    "calf": ("lowerleg01", "foot"),
                    "forearm": ("lowerarm01", "wrist"),
                    "upperarm": ("upperarm01", "lowerarm01"),
                }[part]
                bone = proximal + side
                a, b = heads[bone], heads[distal + side]
                origin = a + (b - a) * (0.925 if part == "forearm" else 0.5)
                z = (a - b) / np.linalg.norm(a - b)
                x = np.cross([0, 1, 0], z)
                x /= np.linalg.norm(x)
                basis = np.array([x, np.cross(z, x), z])
            elif part == "knee":
                bone = "lowerleg01" + side
                origin = heads[bone].copy()
                origin[0] = 95 * sign
            else:
                bone, origin = {
                    "chest": ("spine02", [80 * sign, -53, 255]),
                    "abdomen": ("spine04", [0, -50, 90]),
                    "glute": ("root", [85 * sign, -10, -65]),
                    "flank": ("spine03", [120 * sign, -40, 155]),
                    "back": ("spine02", [0, -20, 225]),
                    "whole": ("root", [75 * sign, -10, -38]),
                }[part]
            mat = m[:, names.index(bone)]
            center = mat[:, :, :3] @ origin + mat[:, :, 3] * 10
            if part == "knee":
                mat = m[:, names.index("root")]
            axes = basis @ mat[:, :, :3].transpose(0, 2, 1)
            matrices.append(np.column_stack([center, axes.reshape(len(m), 9)]))
    return np.array(matrices)


def check(name, m, tail, ids):
    if name in ("natural", "long"):
        monitor(
            name,
            m,
            tail,
            ids,
            gain_scale=0 if name == "natural" else 1,
            tail_value=0 if name == "long" else 0.06,
        )
    else:
        monitor(str(joints / name), m, tail, ids)


def read_anchor(folder):
    # Trajectories are used for geometry only. No timing or GPU claims for these clips.
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    assert json.loads((folder / "audit.json").read_text())["steps"] == 436
    with np.load(folder / "trajectory.npz") as data:
        ids = data["ids"]
        x = data["x"][:, : len(ids)].astype(float) * 1000
    assert x.shape == (437, len(ids), 3) and np.isfinite(x).all()
    return ids, x


def build():
    (p0, c0, p, c), m, index, tail = targets()
    ids, _ = read(joints / "knees")
    ids = ids.astype(int)
    active = rig["mobility"][ids] > 0
    live = ids[active]
    blobs = {}

    def add(key, data, dtype="i2", scale=1, temporal=False):
        if dtype == "i2":
            data = np.rint(data * scale)
            assert abs(data).max() < 32767
        a = np.asarray(data, dtype="<" + dtype)
        if temporal:
            a = np.diff(a, axis=0, prepend=np.zeros_like(a[:1]))
        blobs[key] = base64.b64encode(gzip.compress(a.tobytes(), compresslevel=4, mtime=0)).decode()
        print(key, a.shape, len(blobs[key]), flush=True)

    (start, control, blend), mesh = refine(rig)
    assert len(p[0]) < 65536
    add("highTri", mesh["faces"], "u4")
    add("start", start, "u4")
    add("control", control, "u2")
    add("blend", blend, "f4")
    add("tri", rig["faces"], "u2")
    add("innerTri", reserve["f"], "u2")
    add("poses", index, "u2")
    add("frames", frames(m), "f4")
    add("live", live, "u2")
    add("weights", zones(live), "f4")
    add("mask", arm_weights(live), "f4")
    add("tail", tail, "u2")
    add("pose", p, scale=20, temporal=True)
    add("inner", c, scale=20, temporal=True)
    add("oldPose", p0 - p, scale=20)
    add("oldInner", c0 - c, scale=20)
    for name in ("knees", "gated", "natural", "long"):
        folder = joints / name if name in ("knees", "gated") else Path(name)
        other, y = read_anchor(folder) if name in ("natural", "long") else read(folder)
        np.testing.assert_array_equal(other, ids)
        check(name, m, tail, ids)
        delta = y[:, active] - (p0 if name == "gated" else p)[index][:, live]
        if name == "knees":
            base = delta
        else:
            delta -= base
        add(name, delta, scale=20, temporal=True)
    data = {
        "nh": len(mesh["vertices_cm"]),
        "n": len(p[0]),
        "nc": len(c[0]),
        "steps": len(index),
        "names": groups,
        "blobs": blobs,
    }
    html = (here / "studio.html").read_text()
    for marker, file in [("/*MODEL*/", "model.js"), ("/*RENDER*/", "render.js"), ("/*APP*/", "app.js")]:
        html = html.replace(marker, (here / file).read_text())
    payload = json.dumps(data, separators=(",", ":"))
    Path("SF7_Studio.html").write_text(html.replace("/*SCENE*/", payload))


if __name__ == "__main__":
    build()
