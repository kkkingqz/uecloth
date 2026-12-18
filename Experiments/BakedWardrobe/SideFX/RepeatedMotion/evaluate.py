"""Per-frame measurements in mm. Classify actual pairs before subtracting any baseline."""

import ctypes as ct
import json
import sys
from pathlib import Path

import numpy as np

from sequence import rig, schedule, sequence

# isort: split
from analysis import component, table
from diagnose import ptr, reserve
from drives import field, gains, region_map

from joints import bake_arms, knees

rest = rig["vertices_cm"] * 10
bones = rig["labels"][rig["indices"][np.arange(len(rest)), np.argmax(rig["weights"], axis=1)]]
arm = np.char.startswith(bones, "lowerarm")
arm_area = arm | np.char.startswith(bones, "upperarm") | np.char.startswith(bones, "wrist")
knee = np.zeros(len(rest), bool)
for side in [".L", ".R"]:
    k = rig["bone_heads_cm"][list(rig["labels"]).index("lowerleg01" + side)] * 10
    knee |= np.linalg.norm(rest - k, axis=1) < 140
groups = np.where(knee, 1, np.where(arm_area, 2, 0))
keys = [
    prefix + "_" + zone
    for prefix in ("target", "skin", "extra", "core", "targetcore")
    for zone in ("other", "knee", "arm")
] + ["core_self"]


def contacts(p, c, y):
    f = np.ascontiguousarray(rig["faces"], "i")
    cf = np.ascontiguousarray(reserve["f"], "i")
    z = groups[f].max(1).astype("i")
    out = np.zeros((len(p), 16), "i")
    lib = ct.CDLL("./areas.so")
    lib.count_by_area.restype = None
    lib.count_by_area(
        len(p),
        p.shape[1],
        len(f),
        ptr(f),
        ptr(p),
        c.shape[1],
        len(cf),
        ptr(cf),
        ptr(c),
        ptr(y),
        ptr(z),
        ptr(out),
    )
    return out


def read(name):
    folder = Path(name)
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    mon = json.loads((folder / "telemetry.json").read_text())
    assert mon["gpu_pid"] and any(row["process_mib"] for row in mon["data"])
    d = np.load(folder / "trajectory.npz")
    ids = d["ids"]
    x = d["x"][:, : len(ids)].astype(float) * 1000
    assert np.isfinite(x).all()
    return ids, x


def monitor(name, m, tail, ids, *, gain_scale=1.0, tail_value=0.06):
    expected = field(m, ids, region_map(gains("repeat", "body")) * gain_scale, "repeat")
    a = np.load(name + "/actual.npz")
    actual = a["a"][:, : len(ids), [0, 2, 1]] * [1, -1, 1]
    np.testing.assert_allclose(expected, actual, atol=0.001)
    mask = a["mask"]
    assert (mask.sum(1) == 1273).all()
    vals = a["ratio"]
    assert (mask[1:] == mask[1]).all()
    want = np.where(tail, tail_value, 0.01)
    np.testing.assert_allclose(
        vals[mask].reshape(len(m), -1), np.broadcast_to(want[:, None], (len(m), 1273)), atol=1e-7
    )
    assert np.all(vals[1:, ~mask[1]] == vals[1, ~mask[1]])
    return want, np.linalg.norm(actual, axis=2).max(1)


def measure(name):
    source = "knees" if name == "baked" else name
    ids, x = read(source)
    p, c, m = sequence()
    move, tail = schedule(p)
    if name == "reference":
        tail[:] = False
    ratio, acc = monitor(source, m, tail, ids)
    if source == "knees":
        p, c = knees(p, m), knees(c, m)
    p = p.astype(float) * 1000
    c = c.astype(float) * 1000
    if name == "baked":
        old = x
        x = p[:, ids] + bake_arms(ids, x - p[:, ids])
        np.testing.assert_allclose(x[:, ~arm_area[ids]], old[:, ~arm_area[ids]], atol=1e-9)
        vertices = p.copy()
        vertices[:, ids] = x
        np.savez(
            "baked.npz",
            skin=(vertices / 1000).astype("f"),
            core=(c / 1000).astype("f"),
            faces=rig["faces"],
            core_faces=reserve["f"],
            fps=60,
        )
        x = np.load("baked.npz")["skin"][:, ids].astype(float) * 1000
    delta = x - p[:, ids]
    assert np.max(abs(delta[:, rig["mobility"][ids] == 0])) < 0.002
    v, _ = component("fast", m, ids, delta)
    tangent, _ = component("turn", m, ids, delta)
    disp = np.linalg.norm(delta, axis=2)
    y = p.copy()
    y[:, ids] = x
    pairs = contacts(p, c, y)
    regions = {}
    for label, mask in [
        ("forearm", arm),
        ("knee", knee),
        ("upperarm", np.char.startswith(bones, "upperarm")),
    ]:
        sub = mask[ids] & (rig["mobility"][ids] > 0)
        regions[label] = disp[:, sub].max(1)
        regions[label + "_mean"] = disp[:, sub].mean(1)
    rows = []
    for t, counts in enumerate(pairs):
        rows.append(
            dict(
                frame=t,
                moving=int(move[t]),
                ratio=ratio[t],
                acc=acc[t],
                vertical=v[t, 0],
                yaw=tangent[t, 0],
                belly=v[t, 2],
                glute=v[t, 3],
                **{k: d[t] for k, d in regions.items()},
                **dict(zip(keys, counts)),
            )
        )
    table(name + ".csv", rows)
    for a, b in [(120, 261), (261, 436)]:
        print(
            name,
            a,
            b,
            "peak arm knee",
            regions["forearm"][a : b + 1].max(),
            regions["knee"][a : b + 1].max(),
        )
        print(dict(zip(keys, pairs[a : b + 1].sum(0).tolist())))
    return rows


if __name__ == "__main__":
    for k in sys.argv[1:]:
        measure(k)
