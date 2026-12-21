"""Initial anatomical controls for the untouched Anny S P0 mesh. Rest coordinates in cm."""

import json
from pathlib import Path

import numpy as np


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def band(t, a, b, c, d):
    return smooth((t - a) / (b - a)) * smooth((d - t) / (d - c))


def fields(top, s, profile):
    p = s["vertices_cm"]
    x, y, z = p.T
    labels = list(top["labels"])
    joint = dict(zip(labels, s["bone_heads_cm"]))
    result = {}

    def bone(prefix, tail=""):
        match = np.array([n.startswith(prefix) and n.endswith(tail) for n in labels])
        return (match[top["indices"]] * top["weights"]).sum(1)

    trunk = bone(("spine", "pelvis", "breast."))
    front = smooth((-y - 1) / 7)
    width = abs(x)
    centre = smooth((14.5 - width) / 6)
    bust = float(s["bust_z"])
    waist = float(s["waist_z"])
    hip = float(s["hips_z"])
    result["abdomen"] = trunk * front * centre * band(z, hip - 2, waist - 9, waist + 2, bust - 6)
    result["back"] = trunk * smooth((y + 2) / 6) * band(z, 0, 8, 34, 44)
    for side, sign in [(".L", 1), (".R", -1)]:
        lateral = sign * x
        result["chest" + side] = (
            trunk
            * smooth((-y - 6) / 6)
            * smooth(lateral / 4)
            * smooth((17 - lateral) / 5)
            * band(z, bust - 10, bust - 4, bust + 2, bust + 12)
        )
        result["glute" + side] = (
            smooth(lateral / 4)
            * smooth((21 - lateral) / 7)
            * smooth((y + 3) / 7)
            * band(z, hip - 12, hip - 3, hip + 4, hip + 12)
            * (trunk + bone("upperleg", side))
        )
        result["flank" + side] = trunk * smooth((lateral - 7) / 6) * band(z, hip - 1, 4, 25, 37)
        for region, b0, b1, b2 in [
            ("upperarm", "upperarm", "upperarm01", "lowerarm01"),
            ("forearm", "lowerarm", "lowerarm01", "wrist"),
            ("thigh", "upperleg", "upperleg01", "lowerleg01"),
            ("calf", "lowerleg", "lowerleg01", "foot"),
        ]:
            a = joint[b1 + side]
            axis = joint[b2 + side] - a
            u = (p - a) @ axis / (axis @ axis)
            result[region + side] = bone(b0, side) * band(u, 0.04, 0.29, 0.60, 0.93)
    names = list(profile)
    assert names[0] == "fixed" and set(result) == set(names[1:])
    raw = np.stack([result[k] for k in names[1:]], axis=1)
    # Diffuse on the mesh, never across nearby but disconnected surfaces.
    t = top["faces"]
    i, j = np.concatenate([t[:, [k, k - 1]] for k in range(3)]).T
    degree = np.bincount(i, minlength=len(p)).clip(1)
    for _ in range(2):
        sums = np.zeros_like(raw)
        np.add.at(sums, i, raw[j])
        raw = 0.65 * raw + 0.35 * sums / degree[:, None]
    off = bone(("head", "eye", "wrist", "finger", "metacarpal", "foot", "toe", "neck")) > 0.5
    raw[off] = 0
    for name in ("lowerarm01", "lowerleg01", "wrist", "foot"):
        for side in [".L", ".R"]:
            radius = 4 if "arm" in name or name == "wrist" else 6
            raw *= smooth(
                (np.linalg.norm(p - joint[name + side], axis=1) - radius * 0.72) / (radius * 0.62)
            )[:, None]
    raw[raw < 0.001] = 0
    raw /= np.maximum(raw.sum(1, keepdims=True), 1.0)
    weights = np.column_stack([np.maximum(0.0, 1 - raw.sum(1)), raw])
    np.testing.assert_allclose(weights.sum(1), 1.0, atol=1.0e-6)
    mobility, depth = (
        weights @ np.array([v[key] for v in profile.values()]) for key in ["mobility", "depth_mm"]
    )
    assert mobility.min() >= 0 and mobility.max() <= 1 and np.all(mobility[off] == 0)
    return {
        "zones": np.array(names),
        "region_weights": weights.astype("f"),
        "mobility": mobility.astype("f"),
        "target_mm": depth.astype("f"),
    }


def config():
    return json.loads(Path(__file__).with_name("zones.json").read_text())
