"""Place closed seams around the resting figure. Does not set fabric rest lengths."""

import ctypes as ct
import os, json
from pathlib import Path

import numpy as np


def audit(body, faces, v, f):
    lib = ct.CDLL("./pairs.so")
    lib.measure.restype = None
    body, v = [np.ascontiguousarray(x, dtype="d") for x in (body, v)]
    faces, f = [np.ascontiguousarray(x, dtype="i") for x in (faces, f)]
    assert body.shape == (len(v), 68558, 3) and v.shape[2] == 3
    assert f.min() >= 0 and f.max() < v.shape[1]
    hits = np.zeros((len(body), 4), "i")
    ptr = lambda a: ct.c_void_p(a.ctypes.data)
    lib.measure(
        len(body),
        body.shape[1],
        len(faces),
        ptr(faces),
        ptr(body),
        v.shape[1],
        len(f),
        ptr(f),
        ptr(v),
        ptr(hits),
    )
    return hits


def clip01(x):
    return x.clip(0, 1)


def ease(x):
    t = clip01(x)
    return t * t * (3 - 2 * t)


def around(angle, z, flare=0):
    # Horizontal start envelope. Use approximate uniform arc length on rounded sections.
    levels = [-480, -360, -190, -68, 10, 85, 150, 195, 240, 274, 315, 355, 420]
    w = np.interp(z, levels, [225, 222, 219, 221, 211, 187, 165, 163, 181, 183, 184, 195, 215]) + flare
    low = (
        np.interp(
            z, levels, [-159, -161, -171, -169, -177, -188, -181, -188, -213, -213, -195, -176, -161]
        )
        - flare
    )
    high = np.interp(z, levels, [55, 53, 67, 124, 121, 95, 72, 72, 79, 87, 95, 97, 90]) + flare
    t = angle + 0.113 * np.sin(2 * angle)
    a, b = np.sin(t), np.cos(t)
    n = (abs(a) ** 3 + abs(b) ** 3) ** (1 / 3)
    return np.column_stack([w * a / n, (high + low) / 2 - (high - low) / 2 * b / n, z])


def position(name, part, q, piece):
    u, y = q.T
    edges = {e["name"]: e for e in piece["edges"]}
    if part == "underband":
        return around(np.pi * (0.5 + 2 * u / u.max()), 500 - 319.4 - y)
    if part == "waistband":
        div = edges["bottom_front"]["path"][0][1][0]
        return around(np.interp(u, [0, div, u.max()], [-0.5, 0.5, 1.5]) * np.pi, 204 - y)
    from patterns import trace

    side = trace(next(e for key, e in edges.items() if key.startswith("side")))
    if side[0, 1] > side[-1, 1]:
        side = side[::-1]
    width = np.interp(y, side[:, 1], abs(side[:, 0]))
    s = 1 if part == "front" else -1
    if name == "W49":
        dart = trace(edges["dart_a_L" if s == 1 else "dart_b_R"])[::s]
        other = trace(edges["dart_b_L" if s == 1 else "dart_a_R"])[::-s]
        d1, d2 = [np.interp(y, d[:, 1], d[:, 0]) for d in (dart, other)]
        d1, d2 = np.minimum(d1, d2), np.maximum(d1, d2)
        width -= d2 - d1
        u = u - np.sign(u) * (abs(u) - d1).clip(0, d2 - d1)
    theta = np.pi / 2 * u / width + (0 if s == 1 else np.pi)
    if name in ("W44", "W49"):
        h = 80 if name == "W44" else 40
        flare = 0 if h == 80 else 35 * ease((y - 170) / 210)
        return around(theta, 204 - h - y - 8 * ease((50 - y) / 50), flare)
    z = 500 - y
    flare = 83 * ease((y - 570) / 360) if name == "W30" else 0
    a = around(theta, z, flare)
    if name == "W30":
        a[:, 0] *= 1 - 0.087 * ease((z - 255) / 37) * ease((370 - z) / 49)
    # Unfold the shoulder as a curved bridge over the arm and neck.
    depth = (y - np.maximum(0, (abs(u) - 65) * 0.3462)).clip(0)
    t = clip01(depth / 88) * np.pi / 2
    x = s * u * (1.0 + 0.30 * ease((170 - abs(u)) / 80) * ease((140 - y) / 100))
    shoulder = np.column_stack([x, -16 - s * 108 * np.sin(t), z + 27 * np.sin(2 * t)])
    mix = ease((y - 75) / 135)[:, None]
    return a * mix + shoulder * (1 - mix)


def place(name):
    from patterns import root

    pieces = json.load(open(root / f"garments/{name}.json"))["sizes"]["L"]["pieces"]
    data = dict(np.load(name + "_flat.npz"))
    idx = data["labels"]
    q = data["uv"]
    v = np.zeros((len(q), 3))
    for k, p in pieces.items():
        m = data["panel"] == k
        v[m] = position(name, k, q[m], p)
    p = np.zeros((idx.max() + 1, 3))
    np.add.at(p, idx, v)
    p /= np.bincount(idx)[:, None]
    e = data["edges"]
    for _ in range(4):
        a, b = np.concatenate([e, e[:, ::-1]]).T
        c = np.zeros_like(p)
        np.add.at(c, a, p[b])
        p = p * 0.6 + 0.4 * c / np.bincount(a)[:, None]
    r = np.linalg.norm(np.diff(p[e], axis=1), axis=2).ravel() / (1000 * data["rest"])
    rig = np.load(Path(os.environ["DENSE"]) / "rig.npz")
    f = data["f"]
    hits = audit(rig["vertices_cm"][None] * 10, rig["faces"], p[None], f)[0]
    print(
        name,
        hits,
        np.round(np.percentile(r, [0, 5, 50, 95, 100]), 2),
        np.round(p[f[hits[2:][hits[2:] >= 0]]].mean(1), 1),
    )
    np.savez(name + ".npz", start=p / 1000, **data)
    return hits[:2].sum()


if __name__ == "__main__":
    from patterns import budget

    assert sum(map(place, budget)) == 0
