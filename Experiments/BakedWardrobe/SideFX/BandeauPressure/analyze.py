"""Geometry diagnostics in mm and ml, independent of Hython."""

import ctypes as ct
import json
import sys
from pathlib import Path

import numpy as np
from model import END, inputs, target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CuffCompression"))
from measure import area, check_shell, folds, initialize, save

KEYS = [0, 30, 58, 76, 104, 132]


def volume(tris):
    v = np.linalg.det(tris) / 6
    return v.sum() * 1e6, np.average(tris.sum(1) / 4, axis=0, weights=v) * 1000


def profile(data, folder, lib):
    root = Path(folder)
    r = dict(np.load(root / "trajectory.npz"))
    meta = json.loads((root / "audit.json").read_text())
    assert meta["case"] == folder
    full = data["body"][0].astype("f").astype(float)
    ids = r["ids"]
    tri = np.ascontiguousarray(r["faces"], "i")
    check_shell(tri)
    n = len(ids) + 1
    x = r["positions"]
    assert x.shape[0] == END + 1 and np.isfinite(x).all()
    s = x[:, :n].copy()
    b = x[:, n:].copy()
    np.testing.assert_array_equal(s[0, :-1], full[ids])
    np.testing.assert_allclose(s[:, :-1][:, ~r["free"]] - full[ids[~r["free"]]], 0, atol=1e-6)
    t = s[0, tri]
    v0, c0 = volume(t)
    assert v0 > 0
    normals = area(t)
    unit = np.zeros_like(s[0])
    for k in range(3):
        np.add.at(unit, tri[:, k], normals)
    unit /= np.linalg.norm(unit, axis=1)[:, None]
    free = np.r_[r["free"], False]
    xx, yy, zz = s[0].T
    core = free & (yy < -0.150) & (abs(xx) > 0.027) & (abs(xx) < 0.143) & (zz > 0.201) & (zz < 0.334)
    if "rigid" not in folder:
        np.testing.assert_array_equal(core, r["lobe"])
    tissue = np.ascontiguousarray(data["faces"], "i")
    changed = np.zeros(len(full), "f")
    changed[ids[r["free"]]] = 1.0
    # No excluded triangle can enter the swept axis-aligned box.
    allp = np.vstack([s[:, :-1].reshape(-1, 3), b.reshape(-1, 3)])
    moving = changed[tissue].any(1)
    f = full[tissue]
    keep = moving | ((f.max(1) >= allp.min(0) - 0.001) & (f.min(1) <= allp.max(0) + 0.001)).all(1)
    tissue = tissue[keep]
    cloth = r["tri"]
    if b.shape[1]:
        start, _, faces, grip, press = inputs(data["body"], folder)
        np.testing.assert_array_equal(cloth, faces)
        np.testing.assert_array_equal(b[0], start.astype("f"))
        front = (start[:, 1] < -0.18) & (abs(start[:, 0]) < 0.12) & ~grip
    out = []
    for i, p in enumerate(s):
        state = p[tri]
        v, center = volume(state)
        delta = (p - s[0]) * 1000
        normal = (delta * unit).sum(1)
        a = area(state)
        swept = ((normals + 4 * area((state + t) / 2) + a) * (state - t).mean(1)).sum(1) / 6 * 1e6
        np.testing.assert_allclose(swept.sum(), v - v0, atol=1e-6)
        body = full.copy()
        body[ids] = p[:-1]
        dx, dy, dz = delta[core].mean(0)
        row = {
            "case": folder,
            "frame": i,
            "skin_x": dx,
            "skin_y": dy,
            "skin_z": dz,
            "left_z": delta[core & (xx < 0), 2].mean(),
            "right_z": delta[core & (xx > 0), 2].mean(),
            "centroid_x": center[0] - c0[0],
            "centroid_y": center[1] - c0[1],
            "centroid_z": center[2] - c0[2],
            "inward": -normal[free].min(),
            "outward": normal[free].max(),
            "volume_ml": v,
            "loss_pct": (1 - v / v0) * 100,
            "in_ml": -np.minimum(0, swept).sum(),
            "out_ml": np.maximum(0, swept).sum(),
            "speed": np.linalg.norm(p[free] - s[max(i - 1, 0), free], axis=1).mean() * 60000,
            "flipped": int(((normals * a).sum(1) <= 0).sum()),
            "shell_folds": folds(lib, tri, p),
            "new_skin": lib.added(
                len(tissue), tissue.ctypes.data, full.ctypes.data, body.ctypes.data, changed.ctypes.data
            ),
            "intersections": 0,
            "patch_hits": 0,
            "cloth_folds": 0,
            "original_hits": 0,
            "fabric_x": "",
            "fabric_z": "",
        }
        if b.shape[1]:
            np.testing.assert_allclose(
                b[i, grip],
                target(start, grip, min(i, 30) if folder.endswith("_still") else i, press)[grip],
                rtol=0,
                atol=1e-5,
            )

            def hits(y, i=i):
                flags = np.zeros(len(tissue), "i")
                count = lib.locate(
                    len(tissue),
                    tissue.ctypes.data,
                    y.ctypes.data,
                    len(cloth),
                    cloth.ctypes.data,
                    b[i].ctypes.data,
                    flags.ctypes.data,
                )
                return count, flags[moving[keep]].sum()

            row["intersections"], row["patch_hits"] = hits(body)
            row["original_hits"] = hits(full)[0]
            row["cloth_folds"] = folds(lib, cloth, b[i])
            row["fabric_x"], row["fabric_z"] = (b[i, front] - b[0, front]).mean(0)[[0, 2]] * 1000
        out.append(row)
    save(root / "frames.csv", out)
    tele = json.loads((root / "telemetry.json").read_text())["data"]
    active = {r["sample"][0] for r in tele if r["sample"] and r["sample"][1] > 0}
    summary = {
        "case": folder,
        "skin_z30": out[30]["skin_z"],
        "lift": out[58]["skin_z"] - out[30]["skin_z"],
        "twist": out[104]["skin_x"] - out[76]["skin_x"],
        "peak_in": max(v["inward"] for v in out),
        "peak_out": max(v["outward"] for v in out),
        "peak_volume_pct": max(abs(v["loss_pct"]) for v in out),
        "active_samples": len(active),
        "wall_s": json.loads((root / "exit.json").read_text())["elapsed_s"],
    }
    for k in (
        "flipped",
        "shell_folds",
        "new_skin",
        "intersections",
        "patch_hits",
        "cloth_folds",
        "original_hits",
    ):
        summary[k] = sum(v[k] > 0 for v in out)
    print(folder, *[round(float(x), 3) for x in list(summary.values())[1:]], flush=True)
    return out, summary


if __name__ == "__main__":
    lib = initialize()
    lib.added.argtypes = [ct.c_int] + [ct.c_void_p] * 4
    data = dict(np.load(sys.argv[1]))
    timeline = []
    summary = []
    for folder in sys.argv[2:]:
        rows, stats = profile(data, folder, lib)
        timeline.extend(rows)
        summary.append(stats)
    save("summary.csv", summary)
    save("timeline.csv", timeline)
    save("poses.csv", [r for r in timeline if r["frame"] in KEYS])
