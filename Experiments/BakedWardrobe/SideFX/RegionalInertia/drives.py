"""Matrices in cm, P0 and Reserve in metres, Z up."""

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "FreeOscillation"))
from excitation import poses, rig, root


@lru_cache(maxsize=1)
def motion(action):
    if action == "repeat":
        from RepeatedMotion.sequence import sequence

        return sequence()
    if action == "fast":
        return poses("fast")
    if action == "side":
        p, c, m = poses("pulse")
        shift = m[:, 0, 2, 3].copy()
        m[:, :, 2, 3] -= shift[:, None]
        m[:, :, 0, 3] += shift[:, None]
        d = shift[:, None, None] * np.array([1, 0, 0]) / 100
        return (p[:1] + d).astype("f"), c[:1] + d, m
    if action != "turn":
        raise ValueError(action)
    data = np.load(root / "series.npz")
    idx = np.r_[np.zeros(120, int), np.arange(695, 726), np.full(70, 725)]
    return tuple(data[k][idx] for k in ["p", "c", "m"])


groups = ("chest", "abdomen", "glute", "flank", "back", "thigh", "calf", "upperarm", "forearm")
torso = groups[:5]


def gains(action, mode):
    if mode == "custom":
        import json

        from regional_settings import parse

        base = Path.cwd() if Path("settings.json").is_file() else Path.cwd().parent
        data = json.loads((base / "settings.json").read_text())
        data.pop("tail_damping", None)  # Validated separately by OscillationDecay.
        clip, values = parse(data)
        if action != clip:
            raise ValueError(action)
        return dict.fromkeys(groups, 1) | values
    value = 3 if action == "turn" else 9
    active = {"base": (), "all": groups, "body": torso, "chest": ("chest",)}[mode]
    return {name: (value if name in active else 1) for name in groups}


def region_map(settings):
    labels = [z.split(".")[0] for z in rig["zones"][1:]]
    w = rig["region_weights"][:, 1:].astype(float)
    # Normalise within the mobile zones. Material stiffness already varies with mobility.
    scalar = (w @ np.array([settings[k] - 1 for k in labels])) / np.maximum(w.sum(1), 1e-10)
    # Outside a selected region the direct drive is zero even on its blended rim.
    dominant = np.array(labels)[w.argmax(1)]
    scalar[np.isin(dominant, [k for k, v in settings.items() if v == 1])] = 0
    scalar[rig["mobility"] == 0] = 0
    return scalar


def coefficients(mat, action):
    """Rigid root motion. Turn around the pelvis includes angular and radial acceleration."""
    i = list(rig["labels"]).index("root")
    pivot = rig["bone_heads_cm"][i] / 100
    r = mat[:, i, :, :3]
    x = r @ pivot + mat[:, i, :, 3] / 100
    # Columns are translation, response at unit X and response at unit Y.
    sample = np.stack([x, r[:, :, 0], r[:, :, 1]], axis=1)
    a = np.zeros_like(sample)
    a[1:-1] = -np.diff(sample, n=2, axis=0) * 3600
    if action == "fast":
        # Isolate vertical drive for an exact input match with SF7_Inertia.
        a[:, :, :2] = 0
    if action == "repeat":
        # Use the same gains as in isolated clips, 9 for squat Z and 3 for yaw.
        rotating = np.linalg.norm(np.diff(r, axis=0), axis=(1, 2)) > 1e-7
        a[:, :, :2] *= np.r_[False, rotating[1:] & rotating[:-1], False][:, None, None] * 0.25
        translating = np.abs(np.diff(x[:, 2])) > 1e-7
        a[:, :, 2] *= np.r_[False, translating[1:] & translating[:-1], False][:, None]
    a[:121] = 0
    a[-71:] = 0
    a[abs(a) < 1e-7] = 0
    return a, pivot


def field(mat, ids, scalar, action):
    a, pivot = coefficients(mat, action)
    uv = rig["vertices_cm"][ids, :2] / 100 - pivot[:2]
    raw = (np.c_[np.ones(len(ids)), uv] @ a) * scalar[ids, None]
    return raw / np.maximum(1, np.linalg.norm(raw, axis=2, keepdims=True) / 30)
