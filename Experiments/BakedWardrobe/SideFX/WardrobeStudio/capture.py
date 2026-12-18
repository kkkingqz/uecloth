"""Pack one measured body and garment into a self-contained Studio scene, in mm."""

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "BodyTuning"))
from scene import frames, rig, reserve, zones, arm_weights
from diagnose import check, table
from blocks import BlockWriter


def pattern(root, item):
    data = np.load(root / "garment.npz")
    assert not data["grip"].any()
    standard = np.load(Path(os.environ["prev"]) / item / "garment.npz")
    material = "tee" if item == "tee" else "garment"

    def fabric(path):
        return json.loads((path / "audit.json").read_text())["settings"][material]

    assert fabric(root) == fabric(Path(os.environ["prev"]) / item)
    stamp = hashlib.sha256(json.dumps(fabric(root), sort_keys=True).encode())
    for key in ("f", "rest"):
        np.testing.assert_array_equal(data[key], standard[key], strict=True)
        stamp.update(data[key].tobytes())
    if item == "tee":
        control = np.load(Path(os.environ["P0"]) / "patterns/G1.npz")
        np.testing.assert_array_equal(data["f"], control["faces"])
        stamp.update(control["rest_uv_cm"].tobytes())
        for body in "SBT":
            seed = np.load(Path(os.environ["P13"]) / body / "input.npz")
            np.testing.assert_array_equal(seed["rest"], data["rest"])
            np.testing.assert_array_equal(seed["tri"], data["f"])
    else:
        belt = data["rest"][:104]
        np.testing.assert_allclose(np.linalg.norm(belt - np.roll(belt, 1, 0), axis=1).sum(), 0.8)
    return data, stamp.hexdigest()


def landmarks(m):
    # Preserve the local axes from Studio. Align cross sections with each rig's own bones.
    result = frames(m)
    base = np.load(Path(os.environ["DENSE"]) / "rig.npz")
    for i, bone in enumerate(
        (
            "spine02",
            "spine04",
            "root",
            "spine03",
            "spine02",
            None,
            None,
            None,
            None,
            "lowerleg01",
            "root",
        )
    ):
        if not bone:
            continue
        for j, side in enumerate((".L", ".R")):
            name = bone + side if i == 9 else bone
            k = list(rig["labels"]).index(name)
            shift = 10 * (rig["bone_heads_cm"][k] - base["bone_heads_cm"][k])
            if i == 9:
                # The previous knee frame follows the actual head except for X.
                shift[1:] = 0
            result[2 * i + j, :, :3] += m[:, k, :, :3] @ shift
    return result


def record(key, item, root, target, out):
    assert str(rig.get("body_id", "S")) == key
    assert json.loads((root / "exit.json").read_text())["exit"] == 0
    audit = json.loads((root / "audit.json").read_text())
    assert audit["counts"]["pressure"] == 1
    run = np.load(root / "trajectory.npz")
    ids = run["ids"].astype("i")
    x = run["x"]
    poses = np.load(target)
    p, c, index = poses["p"], poses["c"], poses["index"]
    assert len(x) == len(index) == audit["steps"] + 1 and np.isfinite(x).all()
    n = len(x)
    assert n == {"tee": 271, "skirt": 437, "free": 318}[item]
    active = np.flatnonzero(rig["mobility"] > 0)
    sub = np.searchsorted(ids, active)
    np.testing.assert_array_equal(ids[sub], active)
    np.testing.assert_array_equal(run["mobility"][: len(ids)], rig["mobility"][ids])
    np.testing.assert_allclose(p[index[0]], rig["vertices_cm"] * 0.01, atol=1.0e-7)
    assert len(active) == 26767
    writer = BlockWriter(out, key + "-" + item)
    writer.add("poses", index, "u2")
    writer.add("frames", landmarks(poses["m"]), "f4")
    writer.add("mask", arm_weights(active), "f4")
    writer.add("tail", poses["tail"], "u2")
    writer.add("innerTri", reserve["f"], "u2")
    writer.add("live", active, "u4")
    writer.add("weights", zones(active), "f4")
    writer.add("highTri", rig["faces"], "u4")
    writer.motion("pose", p * 1000)
    writer.motion("inner", c * 1000)
    residual = np.empty((n, len(active), 3), "f")
    for t, i in enumerate(index):
        residual[t] = (x[t, sub] - p[i, active]) * 1000
    writer.motion("knees", residual)
    stats = {}
    if item != "free":
        data, stamp = pattern(root, item)
        stats["pattern"] = stamp
        cloth = np.ascontiguousarray(x[:, int(data["n"]) :], float) * 1000
        np.testing.assert_allclose(cloth[0], data["start"] * 1000, atol=1.0e-4)
        tri = np.ascontiguousarray(data["f"], "i")
        writer.add("clothTri", tri, "u2")
        writer.add("clothRest", data["rest"] * 1000, "f4")
        # A loose, unpinned skirt can leave the body and fall beyond the int16 window.
        if np.abs(cloth).max() > 1600:
            origin = np.rint(cloth.mean(1))
            writer.add("clothOrigin", origin, "f4")
            writer.motion("cloth", cloth - origin[:, None, :])
        else:
            writer.motion("cloth", cloth)
        rows = []
        for start in range(0, n, 16):
            sl = slice(start, start + 16)
            hits = check(
                p[index[sl]].astype(float) * 1000,
                c[index[sl]].astype(float) * 1000,
                ids,
                np.ascontiguousarray(x[sl, : len(ids)], float) * 1000,
                (cloth[sl], tri),
            )
            for j, a in enumerate(hits):
                t = start + j
                v = cloth[t]
                row = {
                    "frame": t,
                    "contact": int(a[5]),
                    "cloth_self": int(a[6]),
                    "skin_self_added": int(a[0]),
                    "skin_core": int(a[1]),
                    "bottom_z_mm": v[:, 2].min(),
                }
                if item == "skirt":
                    ring = v[:104]
                    row["belt_mm"] = np.linalg.norm(ring - np.roll(ring, 1, axis=0), axis=1).sum()
                    row["belt_z_mm"] = ring[:, 2].mean()
                rows.append(row)
        table(out / (key + "-" + item + ".csv"), rows)
        for field in ("contact", "cloth_self", "skin_self_added", "skin_core"):
            stats[field] = [r[field] for r in rows]
        if item == "skirt":
            stats["belt"] = [round(r["belt_mm"], 1) for r in rows]
        else:
            stats["angle"] = np.round(poses["angle"], 1).tolist()
    writer.save(steps=n, stats=stats)


if __name__ == "__main__":
    body, kind = sys.argv[1:]
    base = Path(os.environ["j"]) / body if kind == "free" else Path.cwd()
    poses = base / ("lift_targets.npz" if kind == "tee" else "targets.npz")
    record(body, kind, base / kind, poses, Path("../pack"))
