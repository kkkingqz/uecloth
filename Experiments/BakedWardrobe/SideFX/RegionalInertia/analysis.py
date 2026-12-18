"""SF7. Compare axes in the rotating body frame, including P0 skin and gravity."""

import json
import os
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from drives import field, gains, motion, region_map, rig
from metrics import axis, measure, table, weights

original = Path(os.environ["INERTIA"])


def folder_for(name):
    return {"fast_base": original / "fast_1", "fast_global": original / "fast_9"}.get(name, Path(name))


def read(name):
    path = folder_for(name)
    raw = np.load(path / "trajectory.npz")
    ids = raw["ids"].astype("i")
    x = np.ascontiguousarray(raw["x"][:, : len(ids)], float) * 1000
    audit = json.loads((path / "audit.json").read_text())
    mon = json.loads((path / "telemetry.json").read_text())
    assert mon["gpu_pid"] and any(row["process_mib"] for row in mon["data"])
    assert json.loads((path / "exit.json").read_text())["exit"] == 0
    support = audit["settings"]["support"]
    assert support["stretchdampingratio"] == 0.01 and not support.get("dostretchvelblend")
    assert audit["steps"] == len(x) - 1 and np.isfinite(x).all()
    return ids, x


def component(action, m, ids, delta):
    w = weights(ids)[:, 1:].T
    if action == "turn":
        # A different azimuth for every sample, so opposite sides cannot cancel.
        i = list(rig["labels"]).index("root")
        radius = rig["vertices_cm"][ids, :2] - rig["bone_heads_cm"][i, :2]
        unit = radius / np.maximum(1e-8, np.linalg.norm(radius, axis=1, keepdims=True))
        local = (delta @ m[:, i, :, :3])[:, :, :2]
        tangent = np.stack([-unit[:, 1], unit[:, 0]], axis=1)
        return (local * tangent).sum(2) @ w.T, (local * unit).sum(2) @ w.T
    if action == "side":
        return delta[:, :, 0] @ w.T, delta[:, :, 1] @ w.T
    bones = [list(rig["labels"]).index(axis(z)) for z in rig["zones"][1:]]
    local = np.einsum("tzi,tzij->tzj", w @ delta, m[:, bones, :, :3])
    return local[:, :, 2], local[:, :, 1]


@lru_cache(maxsize=1)
def load(name, drive_mode=None):
    action, mode = name.split("_")
    mode = drive_mode or mode
    p, c, m = motion(action)
    p = np.ascontiguousarray(p, float) * 1000
    c = np.ascontiguousarray(c, float) * 1000
    ids, x = read(name)
    assert len(p) == len(x) and np.all(m[-71:] == m[-1])
    delta = x - p[:, ids]
    assert abs(delta[:, rig["mobility"][ids] == 0]).max() < 0.002
    track, _ = component(action, m, ids, delta)

    def center(v):
        return v - v[-6:].mean(0)

    track = center(track)
    scalar = region_map(gains(action, "all" if mode == "global" else mode))
    acc = field(m, ids, scalar, action)
    if mode == "global":
        np.testing.assert_allclose(
            acc[:, :, 2],
            np.broadcast_to((np.load(folder_for(name) / "field.npy") + 9.81)[:, None], acc.shape[:2])
            * (rig["mobility"][ids] > 0),
            atol=1e-5,
        )
    elif mode != "base":
        saved = np.load(Path(name) / "drive.npz")
        np.testing.assert_allclose(saved["acc"], acc, atol=1e-5)
        np.testing.assert_allclose(saved["attrs"][: len(ids), 2], scalar[ids], atol=1e-6)
        actual = np.load(Path(name) / "actual.npz")["a"][:, : len(ids), [0, 2, 1]] * [1, -1, 1]
        np.testing.assert_allclose(actual, acc, atol=0.001)
        assert np.max(np.abs(actual[-71:])) < 0.001
    assert not acc[-71:].any()
    return p, c, m, ids, x, track, np.linalg.norm(acc, axis=2).max(1)


if __name__ == "__main__":
    table("summary.csv", [measure(name, load) for name in sys.argv[1:]])
