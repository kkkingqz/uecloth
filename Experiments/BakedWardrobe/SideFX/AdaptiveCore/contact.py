"""Reconstruct full P0 skin, check contact with the tools and both static cores."""

import ctypes as ct
import json
import os
import sys
from pathlib import Path

import numpy as np
from model import read

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "StandingGravity"))
from measure import normal, swept_ml, table, volume

lib = ct.CDLL("./pressure.so")
lib.test_frames.restype = lib.moving_tool.restype = None


def ptr(a):
    assert a.flags.c_contiguous and a.dtype in (np.float64, np.int32, np.float32)
    return ct.c_void_p(a.ctypes.data)


def run(name):
    folder = Path(name)
    body, mode = name.split("_")
    d = read(body)
    sim = np.load(folder / "trajectory.npz")
    n = len(sim["ids"])
    ids = sim["ids"].astype("i")
    x = np.ascontiguousarray(sim["x"][:, :n], float) * 1000
    assert np.isfinite(x).all() and len(x) == 331
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    assert json.loads((folder / "telemetry.json").read_text())["gpu_pid"]
    mob = np.load(Path(os.environ["SF70"]) / "rig.npz")["mobility"]
    rest = d["vertices_cm"] * 10
    f = d["faces"].astype("i")
    np.testing.assert_allclose(x[0], rest[ids], atol=0.0001)
    assert np.all(x[:, mob[ids] == 0] == x[0, mob[ids] == 0])

    def core_hits(stage):
        data = np.load(body + "/" + stage + ".npz")
        t = np.ascontiguousarray(data["f"], "i")
        v = np.ascontiguousarray(data["v"], "d")
        out = np.zeros((len(x), 4))
        lib.test_frames(
            len(rest),
            len(f),
            len(t),
            len(x),
            ptr(f),
            ptr(t),
            ptr(rest),
            ptr(v),
            ptr(mob),
            n,
            ptr(ids),
            ptr(x),
            ptr(out),
        )
        return out

    hits = core_hits("Collider")
    reserve = core_hits("Reserve")
    if mode == "final":
        hits, reserve = reserve, hits
    tools = {}
    for shape in ["roller", "plate"] if mode in ("both", "final") else [mode]:
        data = np.load(folder / (shape + ".npz"))
        t = data["f"]
        verts = np.ascontiguousarray(data["v"], "d")
        pairs = np.zeros(len(x), "i")
        lib.moving_tool(
            len(rest),
            len(f),
            len(t),
            len(x),
            ptr(f),
            ptr(t),
            ptr(rest),
            verts.shape[1],
            ptr(verts),
            n,
            ptr(ids),
            ptr(x),
            ptr(pairs),
        )
        tools[shape] = (pairs, float(data["height"]), verts[:, :, 1].max(1))
    mapping = np.full(len(rest), -1)
    mapping[ids] = np.arange(n)
    tri = mapping[f[(mob[f] > 0).any(1)]]
    assert tri.min() >= 0
    base = x[120]
    ref = base[tri]
    origin = normal(x[0, tri])
    rows = []
    for i, p in enumerate(x):
        diff = p - base
        q = p[tri]
        swept = swept_ml(ref, q)
        row = {
            "frame": i,
            "added_pairs": int(hits[i, 0]),
            "core_pairs": int(hits[i, 1]),
            "core_gap_mm": hits[i, 2],
            "reserve_pairs": int(reserve[i, 1]),
            "turned": int(np.sum((origin * normal(q)).sum(1) < 0)),
            "in_ml": -swept.clip(max=0).sum(),
            "out_ml": swept.clip(min=0).sum(),
            "net_ml": swept.sum(),
            "peak_mm": np.linalg.norm(diff, axis=1).max(),
        }
        for key in ("plate", "roller"):
            if key not in tools:
                continue
            count, z, offset = tools[key]
            sel = (
                (abs(base[:, 2] - z) < 40)
                & (abs(base[:, 0]) < (120 if key == "plate" else 90))
                & (base[:, 1] < -60)
            )
            row[key + "_pairs"] = int(count[i])
            row[key + "_mm"] = diff[sel, 1].max()
            row[key + "_y"] = offset[i]
        rows.append(row)
    rest[ids] = base
    initial = volume(rest, f)
    rest[ids] = x[210]
    np.testing.assert_allclose(volume(rest, f) - initial, rows[210]["net_ml"], atol=0.0001)
    table(folder / "contact.csv", rows)

    def frames(key):
        return sum(r.get(key, 0) > 0 for r in rows)

    def peak(key):
        return max(r.get(key, 0) for r in rows)

    return {
        "trial": name,
        "core": "Reserve" if mode == "final" else "Collider",
        "plate_mm": rows[210].get("plate_mm", 0),
        "roller_mm": rows[210].get("roller_mm", 0),
        "in_ml": rows[210]["in_ml"],
        "out_ml": rows[210]["out_ml"],
        "net_ml": rows[210]["net_ml"],
        "max_abs_net_ml": max(abs(row["net_ml"]) for row in rows[120:]),
        "self_frames": frames("added_pairs"),
        "core_frames": frames("core_pairs"),
        "plate_frames": frames("plate_pairs"),
        "roller_frames": frames("roller_pairs"),
        "other_core_replay_frames": frames("reserve_pairs"),
        "peak_turned": peak("turned"),
        "min_gap_mm": hits[:, 2].min(),
        "hold_drift_mm": np.linalg.norm(x[210] - x[180], axis=1).max(),
        "return_mm": rows[-1]["peak_mm"],
    }


if __name__ == "__main__":
    rows = []
    for name in sys.argv[1:]:
        row = run(name)
        print(row, flush=True)
        rows.append(row)
    table("pressure.csv", rows)
