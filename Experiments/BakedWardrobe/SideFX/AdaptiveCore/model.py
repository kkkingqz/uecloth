"""Independent skin controls and analytic minimum volumes, P0 mm, Z up."""

import json
import os
from pathlib import Path

import numpy as np


def read(body):
    p = Path(os.environ["P0"]) / body
    return {**dict(np.load(p / "topology.npz")), **dict(np.load(p / "neutral.npz"))}


def profile():
    return json.loads(Path(__file__).with_name("profile.json").read_text())


def compression(d, params):
    p = d["vertices_cm"] * 10
    _x, y, z = p.T
    j = dict(zip(d["labels"], 10 * d["bone_heads_cm"]))
    b, _w, h = [d[k] * 10 for k in ("bust_z", "waist_z", "hips_z")]
    blend = params["blend_mm"]

    def ramp(a, r=blend):
        t = np.clip(0.5 + a / (2 * r), 0, 1)
        return t * t * (3 - 2 * t)

    names = list(params["compression"])
    zones = np.zeros((len(p), len(names)))
    zones[:, 0] = 1.0

    def put(key, amount):
        zones[:] *= 1 - amount[:, None]
        zones[:, names.index(key)] += amount

    def bone(prefix, side=""):
        selected = np.array([s.startswith(prefix) and s.endswith(side) for s in d["labels"]])
        return np.clip((selected[d["indices"]] * d["weights"]).sum(1), 0, 1)

    trunk = bone(("spine", "pelvis", "clavicle", "shoulder", "breast."))
    front = ramp(-y - 62, 36)
    put("back", ramp(y + 5, 30) * trunk)
    put("belly", front * trunk * ramp(z - h + 5) * ramp(b - 48 - z))
    put("chest", front * trunk * ramp(z - b + 67, 32) * ramp(b + 85 - z, 35))
    put("seat", ramp(y - 15, 26) * ramp(z - h + 73) * ramp(h + 90 - z))
    cut = np.zeros(len(p))
    for side in [".L", ".R"]:
        for b0, b1, b2, prox, dist, hinge, end in [
            ("upperarm01", "lowerarm01", "wrist", "upperarm", "forearm", "elbow", "wrist"),
            ("upperleg01", "lowerleg01", "foot", "thigh", "calf", "knee", "ankle"),
        ]:
            a, c, e = [j[k + side] for k in (b0, b1, b2)]
            upper = bone(b0[:-2], side)
            lower = bone(b1[:-2], side)
            put(prox, upper * ramp((p - a) @ ((c - a) / np.linalg.norm(c - a)) - 10))
            put(dist, lower)
            along = (p - c) @ ((e - a) / np.linalg.norm(e - a))
            put(hinge, ramp(32 - abs(along)) * np.clip(upper + lower, 0, 1))
            put(end, ramp(42 - (p - e) @ ((c - e) / np.linalg.norm(c - e))) * lower)
            cut += bone(b2, side)
    cut += bone(("neck", "head", "eye", "finger", "metacarpal", "toe"))
    # Exclude distal rigid parts separately, without using a mobility threshold.
    fraction = zones @ np.array(list(params["compression"].values()))
    np.testing.assert_allclose(zones.sum(1), 1, atol=2.0e-6)
    return {
        "compression": fraction,
        "regions": np.array(names),
        "weights_compression": zones,
        "exclude": np.clip(cut, 0, 1),
    }


def primitives(d, params):
    j = dict(zip(d["labels"], d["bone_heads_cm"] * 10))
    # MakeHuman's root is a posterior handle. Both pelvis branches meet
    # at the anatomical pivot used for the SF7 calibration.
    root = (j["pelvis.L"] + j["pelvis.R"]) * 0.5
    h = j["neck01"][2] - root[2]
    b = d["bust_z"] * 10
    scale = h / 495
    parts = []

    def capsule(name, a, b):
        parts.append((name, a, b, params["radius_mm"][name] * scale))

    def ellipsoid(key, c, w, r):
        parts.append((key, c, np.array(params["ellipsoids"][key]) * [w, r, h], 0))

    rib = np.array([0.0, -42.0, root[2] + 0.58 * h])
    pelvis = root + [0.0, -4.0, 0.0]
    ellipsoid("rib", rib, j["upperarm01.L"][0], min(210.0, (b - root[2]) * 0.65))
    ellipsoid("pelvis", pelvis, j["upperleg01.L"][0], min(230.0, (b - root[2]) * 0.77))
    capsule("spine", pelvis, rib)
    bridge = np.array([0.0, -31.0, root[2] + 0.785 * h])
    capsule("spine", rib, bridge)
    for side in (".L", ".R"):
        for prox, dist, start, a, c, e in [
            ("upperarm", "forearm", bridge, "upperarm01", "lowerarm01", "wrist"),
            ("thigh", "calf", pelvis, "upperleg01", "lowerleg01", "foot"),
        ]:
            a, c, e = (j[k + side] for k in (a, c, e))
            capsule("shoulder" if prox == "upperarm" else "hip", start, a)
            capsule(prox, a, c)
            capsule(dist, c, 0.86 * e + 0.14 * c)
    return parts


def vex(parts):
    def vec(a):
        return "set(" + ",".join(f"{v:.8f}" for v in a[[0, 2, 1]] * [0.001, 0.001, -0.001]) + ")"

    lines = ["float core=1.0;"]
    for name, a, b, r in parts:
        if r:
            lines.append(
                f"core=min(core,distance(@P,{vec(a)}+clamp(dot(@P-{vec(a)},{vec(b - a)})/{((b - a) @ (b - a)) * 1.0e-6:.10f},0.0,1.0)*{vec(b - a)})-{r * 0.001:.7f});"
            )
        else:
            lines.append(
                f"core=min(core,(length((@P-{vec(a)})/abs({vec(b)}))-1.0)*{min(b) * 0.001:.7f});"
            )
    return "\n".join(lines)
