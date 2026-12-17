"""Procedural support pose, with the hands and knees on one virtual plane."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from motions import X, rotation, skinner, unit
from tracks import ease, rig, save

labels = rig["labels"].tolist()
j = dict(zip(labels, rig["bone_heads_cm"]))
p = rig["vertices_cm"]
weights = rig["weights"]
groups = rig["indices"][np.arange(len(p)), weights.argmax(1)]
hands = np.isin(
    groups, [i for i, l in enumerate(labels) if l.startswith(("wrist", "finger", "metacarpal"))]
)
knees = (p[:, 2] < -25) & (p[:, 2] > -45)
feet = p[:, 2] < -65
base = skinner(rig, p)


def turn(a, b):
    a, b = unit(a), unit(b)
    return unit(np.cross(a, b)), np.rad2deg(np.arccos(a @ b))


def pose(t, angle=80, hip=52, shin=88, foot=70):
    u = ease(t / 100)
    leg = ease(t / 82)
    reach = ease((t - 5) / 87)
    mat = np.tile(np.eye(4), (len(t), len(labels), 1, 1))
    mat[:, 0] = rotation(X, hip * u, j["root"])
    d = {}
    for label in labels:
        if label.startswith("spine"):
            d[label] = rotation(X, (angle - hip) * u / 5, j[label])
        if label.startswith("neck"):
            d[label] = rotation(X, -6 * u, j[label])
    for sign, side in ((1, ".L"), (-1, ".R")):

        def joint(k, side=side):
            return j[k + side]

        for k, a in [
            ("upperleg01", -hip * u),
            ("lowerleg01", shin * leg),
            ("foot", foot * ease((t - 29) / 53)),
        ]:
            d[k + side] = rotation(X, a, joint(k))
        shoulder, elbow, wrist = [joint(k) for k in ("upperarm01", "lowerarm01", "wrist")]
        local = rotation(X, np.array([-angle]), j["root"])[0, :3, :3]
        prev = np.eye(3)
        for k, v, goal in [
            ("upperarm01", elbow - shoulder, [0.24 * sign, 0.10, -1.0]),
            ("lowerarm01", wrist - elbow, [0.06 * sign, -0.17, -1.0]),
            ("wrist", joint("finger3-3") - wrist, [0.05 * sign, -1.0, 0.0]),
        ]:
            axis, step = turn(v, prev.T @ local @ np.array(goal))
            d[k + side] = rotation(axis, step * reach, joint(k))
            prev = prev @ rotation(axis, np.array([step]), joint(k))[0, :3, :3]
    for i, parent in enumerate(rig["parents"]):
        if parent >= 0:
            mat[:, i] = mat[:, parent] @ d.get(labels[i], np.eye(4))
    return mat[:, :, :3]


def heights(q):
    return np.array([q[sel, 2].min() for sel in (knees, feet, hands)])


def kneel():
    lo, hi = 60.0, 100.0
    for _ in range(18):
        angle = (lo + hi) / 2
        knee, _foot, hand = heights(base(pose(np.array([100]), angle)[0]))
        if hand > knee:
            lo = angle
        else:
            hi = angle
    t = np.arange(301) - 120
    m = pose(t, angle)
    q = np.array([base(x) for x in m])
    support = np.array([heights(x) for x in q])
    print("degree", angle, "heights", support[220])
    floor = p[:, 2].min()
    m[:, :, 2, 3] += (floor - support.min(1))[:, None]
    m[:, :, 1, 3] -= 39 * ease(t / 82)[:, None]
    print("final supports mm", 10 * (support[-1] - support[-1].min()))
    return m


if __name__ == "__main__":
    save("kneel", kneel())
