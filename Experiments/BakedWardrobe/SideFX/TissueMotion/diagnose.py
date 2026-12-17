import ctypes as ct
import sys
from pathlib import Path

import numpy as np
from tracks import reserve, rig

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "StandingGravity"))
from measure import normal, table, volume


def ptr(a):
    assert a.flags.c_contiguous and a.dtype in (np.float64, np.int32)
    return ct.c_void_p(a.ctypes.data)


def check(p, c, ids, y, tool=None):
    lib = ct.CDLL("./contact.so")
    lib.audit.restype = None
    f = np.ascontiguousarray(rig["faces"], "i")
    g = np.ascontiguousarray(reserve["f"], "i")
    z, u = tool if tool is not None else (np.empty((len(p), 0, 3)), np.empty((0, 3), "i"))
    out = np.zeros((len(p), 16))
    w = rig["region_weights"][f]
    focus = (w[:, :, 1:3].sum(2) > 0.25).any(1).astype("i") + 2 * (w[:, :, 3] > 0.25).any(1).astype("i")
    lib.audit(
        len(p),
        p.shape[1],
        len(f),
        ptr(f),
        ptr(p),
        c.shape[1],
        len(g),
        ptr(g),
        ptr(c),
        len(ids),
        ptr(ids),
        ptr(y),
        z.shape[1],
        len(u),
        ptr(u),
        ptr(z),
        ptr(out),
        ptr(focus),
    )
    return out


def load(name):
    d = np.load(name + ".npz")
    return np.ascontiguousarray(d["p"], float) * 1000, np.ascontiguousarray(d["c"], float) * 1000, d["m"]


if __name__ == "__main__":
    for name in sys.argv[1:]:
        p, c, m = load(name)
        a = check(p[::1], c, np.empty(0, "i"), np.empty((0, 3)))
        print(name, a.max(0), flush=True)
        for k in (2, 3, 4):
            print(k, np.where(a[:, k] > a[0, k])[0][:10])
        np.savetxt(name + "_check.txt", a, fmt="%d")


# Inclusive start, entry into the held pose, end of hold, return, last sample.
def events(name):
    if name == "series":
        return {
            "arms": (135, 189, 231, 285, 330),
            "slow": (346, 400, 442, 496, 556),
            "fast": (557, 575, 617, 635, 695),
            "turn": (695, 725, 779, 779, 779),
        }
    return {"kneel": (120, 220, 300, 300, 300)}


def weights(ids):
    f = rig["faces"]
    f = f[(rig["mobility"][f] > 0).any(1)]
    area = np.linalg.norm(normal(rig["vertices_cm"][f]), axis=1)
    w = np.bincount(f.ravel(), weights=np.repeat(area, 3), minlength=len(rig["mobility"]))[ids]
    a = rig["region_weights"][ids] * w[:, None]
    return a / a.sum(0)


def axis(z):
    return {
        "chest": "spine02",
        "abdomen": "spine04",
        "glute": "root",
        "flank": "spine03",
        "back": "spine02",
        "thigh": "upperleg01",
        "calf": "lowerleg01",
        "upperarm": "upperarm01",
        "forearm": "lowerarm01",
    }[z.split(".")[0]] + (z[-2:] if z.startswith(("calf", "thigh", "upperarm", "forearm")) else "")


def run(case):
    import json

    folder = Path(case)
    name, variant = case.split("_")
    p, c, m = load(name)
    d = np.load(folder / "trajectory.npz")
    a = json.loads((folder / "audit.json").read_text())
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    mon = json.loads((folder / "telemetry.json").read_text())
    assert mon["gpu_pid"] and any(a["process_mib"] for a in mon["data"])
    n = len(p)
    ids = d["ids"].astype("i")
    x = np.ascontiguousarray(d["x"][:, : len(ids)], float) * 1000
    assert a["steps"] == n - 1 and len(x) == n and np.isfinite(x).all()
    tool = None
    if (folder / "tool.npz").exists():
        ext = np.load(folder / "tool.npz")
        v = d["x"][:, len(d["mass"]) :] if variant == "band" else ext["v"]
        tool = (np.ascontiguousarray(v, float) * 1000, np.ascontiguousarray(ext["f"], "i"))
    hits = check(p, c, ids, x, tool)
    mob = d["mobility"][: len(ids)]
    y = p[:, ids]
    delta = x - y
    assert abs(delta[:, mob == 0]).max() < 0.002
    # Include the kinematic part of each material zone in the paired comparison.
    full_ids = np.unique(rig["faces"][(rig["mobility"][rig["faces"]] > 0).any(1)])
    w = weights(full_ids)
    if variant == "panel":
        pad = np.zeros((n, len(full_ids), 3))
        pad[:, np.searchsorted(full_ids, ids)] = delta
        world = w.T @ pad
    else:
        np.testing.assert_array_equal(full_ids, ids)
        world = w.T @ delta
    labels = rig["labels"].tolist()
    zones = rig["zones"]
    joints = [labels.index(axis(s)) for s in zones[1:]]
    local = np.einsum("tzi,tzij->tzj", world[:, 1:], m[:, joints, :, :3])
    bones = w[:, 1:].T @ (p[:, full_ids] - p[:1, full_ids])
    surface = rig["region_weights"][ids, 1] > 0.5
    f = rig["faces"][(rig["mobility"][rig["faces"]] > 0).any(1)]
    rows = []
    for i in range(n):
        q = p[i].copy()
        q[ids] = x[i]
        turned = (normal(p[i, f]) * normal(q[f])).sum(1) < 0
        size = volume(q, rig["faces"])
        base = volume(p[i], rig["faces"])
        added, core, cc, raw, rawcore, contact, selfobj, refobj, gap, nt, ns = hits[i, :11]
        ix = np.linalg.norm(delta[i], axis=1).argmax()
        rows.append(
            {
                "frame": i,
                "skin_added": int(added),
                "chest_self": int(hits[i, 11]),
                "abdomen_self": int(hits[i, 12]),
                "chest_core": int(hits[i, 13]),
                "abdomen_core": int(hits[i, 14]),
                "front_tool": int(hits[i, 15]),
                "core_pairs": int(core),
                "core_self": int(cc),
                "pose_self": int(raw),
                "pose_core": int(rawcore),
                "tool_pairs": int(contact),
                "tool_self": int(selfobj),
                "pose_tool": int(refobj),
                "gap_mm": gap,
                "tool_close": int(nt),
                "skin_close": int(ns),
                "turned": int(turned.sum()),
                "skin_ml": size,
                "pose_ml": base,
                "change_ml": size - base,
                "max_mm": np.linalg.norm(delta[i, ix]),
                "vertex": ids[ix],
                "zone": zones[1 + rig["region_weights"][ids[ix], 1:].argmax()]
                if mob[ix] > 0
                else "fixed",
                "front_mm": -q[ids[surface], 1].min(),
                "top_mm": q[ids[surface], 2].max(),
                "bottom_mm": q[ids[surface], 2].min(),
            }
        )
    table(folder / "frames.csv", rows)
    np.savez(
        folder / "metrics.npz", world=world[:, 1:], local=local, bones=bones, zones=zones[1:], hits=hits
    )
    summary = []
    for event, (lo, stop, hold, end, last) in events(name).items():
        block = rows[lo : last + 1]
        top = max(block, key=lambda row: row["max_mm"])
        summary.append(
            dict(
                case=case,
                event=event,
                first=lo,
                stop=stop,
                held=hold,
                end=end,
                last=last,
                max_mm=top["max_mm"],
                at=top["frame"],
                zone=top["zone"],
                chest_self=sum(r["chest_self"] > 0 for r in block),
                chest_core=sum(r["chest_core"] > 0 for r in block),
                abdomen_self=sum(r["abdomen_self"] > 0 for r in block),
                abdomen_core=sum(r["abdomen_core"] > 0 for r in block),
                vertex=top["vertex"],
                **{
                    k: sum(r[k] > 0 for r in block)
                    for k in [
                        "skin_added",
                        "core_pairs",
                        "core_self",
                        "pose_core",
                        "tool_pairs",
                        "tool_self",
                    ]
                },
                turned=max(r["turned"] for r in block),
                pose_volume_delta_ml=max(abs(r["pose_ml"] - rows[0]["pose_ml"]) for r in block),
                skin_volume_delta_ml=max(abs(r["skin_ml"] - rows[0]["skin_ml"]) for r in block),
            )
        )
    table(folder / "conflicts.csv", summary)
    for r in summary:
        print(r, flush=True)
