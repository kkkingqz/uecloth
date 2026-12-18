"""SF7. Local displacements and frame-by-frame triangle checks after stopping."""

import json
import os
import sys
from pathlib import Path

import numpy as np
from excitation import poses, rig, signal

# isort: split
from diagnose import axis, check, normal, table, weights


def load(name):
    action, value = name.split("_")
    p, c, m = poses(action)
    p = np.ascontiguousarray(p, float) * 1000
    c = np.ascontiguousarray(c, float) * 1000
    expected = signal(m, float(value))
    ref = name == "pulse_1"
    folder = Path(os.environ["CTRL"]) / "damping_0.01" if ref else Path(name)
    d = np.load(folder / "trajectory.npz")
    audit = json.loads((folder / "audit.json").read_text())
    mon = json.loads((folder / "telemetry.json").read_text())
    assert mon["gpu_pid"] and any(r["process_mib"] for r in mon["data"])
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    pins = audit["settings"]["support"]
    assert pins["stretchdampingratio"] == 0.01 and not pins.get("dostretchvelblend")
    assert audit["steps"] == len(p) - 1 and audit["settings"]["solve"]["gravityy"] == -9.81
    if not ref:
        np.testing.assert_allclose(np.load(folder / "field.npy"), expected - 9.81, atol=1e-5)
    stop = len(m) - 71
    assert not expected[stop:].any()
    assert np.all(m[stop:] == m[stop])
    ids = d["ids"].astype("i")
    x = np.ascontiguousarray(d["x"][:, : len(ids)], float) * 1000
    assert len(p) == len(x) and np.isfinite(x).all()
    delta = x - p[:, ids]
    assert abs(delta[:, rig["mobility"][ids] == 0]).max() < 0.002
    world = weights(ids)[:, 1:].T @ delta
    bones = [list(rig["labels"]).index(axis(z)) for z in rig["zones"][1:]]
    local = np.einsum("tzi,tzij->tzj", world, m[:, bones, :, :3])
    dz = local[:, :, 2] - local[-6:, :, 2].mean(0)
    return p, c, m, ids, x, dz, expected


def measure(name, loader=load):
    p, c, _, ids, x, dz, field = loader(name)
    stop = len(p) - 71
    free = dz[stop:]
    print(name, stop, free[:20, 0].round(2), flush=True)
    pairs = check(p, c, ids, x)
    f = rig["faces"]
    f = f[(rig["region_weights"][f, 1:3].sum(2) > 0.25).any(1)]
    rows = []
    for i, q in enumerate(p):
        skin = q.copy()
        skin[ids] = x[i]
        turned = ((normal(skin[f]) * normal(q[f])).sum(1) < 0).sum()
        rows.append(
            dict(
                frame=i,
                extra_m_s2=field[i],
                **dict(zip(rig["zones"][1:], dz[i])),
                added_self=int(pairs[i, 0]),
                core=int(pairs[i, 1]),
                chest_self=int(pairs[i, 11]),
                chest_core=int(pairs[i, 13]),
                belly_self=int(pairs[i, 12]),
                belly_core=int(pairs[i, 14]),
                chest_turn=turned,
            )
        )
    table(name + ".csv", rows)
    key = free[:, 0]
    out = {
        "case": name,
        "force_peak": np.max(abs(field)),
        "stop": stop,
        "stop_mm": key[0],
        "min_mm": min(key),
        "max_mm": max(key),
        "span": np.ptp(key),
        "span_R": np.ptp(free[:, 1]),
        "abdomen": np.ptp(free[:, 2]),
        "glute_L": np.ptp(free[:, 3]),
        "thigh_L": np.ptp(free[:, 5]),
        "span_after_100ms": np.ptp(key[6:]),
        "tail_500ms": max(abs(key[30:])),
        "tail_range": np.ptp(key[-6:]),
        "max_turned": max(r["chest_turn"] for r in rows),
    }
    for k in ["added_self", "core", "chest_self", "chest_core", "belly_self", "belly_core"]:
        out[k] = sum(r[k] > 0 for r in rows)
        out[k + "_free"] = sum(r[k] > 0 for r in rows[stop:])
    print(out, flush=True)
    return out


if __name__ == "__main__":
    table("summary.csv", [measure(name) for name in sys.argv[1:]])
