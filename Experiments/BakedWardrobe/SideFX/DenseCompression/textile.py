"""Dense Anny S in stance. Millimetres in pattern design, metres for Vellum."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CompressionSlip"))
from pad import grid

SETTLE, FIT, HOLD, OFF, END = 30, 66, 102, 138, 168


def ease(t):
    u = np.clip(t, 0, 1)
    return u * u * (3 - 2 * u)


def load():
    t = np.arange(END + 1)
    return ease((t - SETTLE) / (FIT - SETTLE)) - ease((t - HOLD) / (OFF - HOLD))


BELTS = {"belt": 810.0, "tight": 705.0, "fitted": 810.0}


def loop(circumference):
    # Same opening, two measured unstretched circumferences. Seam shares vertices.
    nx, nz = 104, 6
    angles = np.arange(nx) * 2 * np.pi / nx
    xy = np.stack([192 * np.cos(angles), 144 * np.sin(angles)], 1)
    scale = circumference / np.linalg.norm(np.roll(xy, -1, 0) - xy, axis=1).sum()

    def ring(s):
        return np.array([[x * s, y * s - 40, z] for z in range(50, 111, 10) for x, y in xy]) * 0.001

    ids = np.arange((nz + 1) * nx).reshape(nz + 1, nx)
    f = np.c_[ids, ids[:, 0]].ravel()[grid(nx, nz)].astype("i")
    path = np.repeat(ring(1)[None], END + 1, axis=0)
    return path, ring(scale), f, np.zeros(path.shape[1], bool)


def close_start(ellipse, body):
    # Intersect each radial ray with the offset convex hull of a band of settled skin.
    # This changes only the starting positions. Rest lengths remain those of loop().
    angle = np.arange(360) * np.pi / 180
    axes = np.stack([np.cos(angle), np.sin(angle)])
    center = np.array([0.0, -0.040])
    q = ellipse.copy()
    for row in q.reshape(7, -1, 3):
        mask = (abs(body[:, 2] - row[0, 2]) <= 0.006) & (abs(body[:, 0]) < 0.220)
        support = ((body[mask, :2] - center) @ axes).max(0) + 0.004
        ray = row[:, :2] - center
        scale = np.min(support / np.maximum(ray @ axes, 1.0e-8), axis=1)
        row[:, :2] = center + ray * scale[:, None]
    return q


def sheet(case):
    if case in BELTS:
        path, rest, tri, grip = loop(BELTS[case])
        if case == "fitted":
            with np.load("../strip_fast/trajectory.npz") as d:
                path[:] = close_start(path[0], d["x"][SETTLE, : len(d["ids"])])
        return path, rest, tri, grip
    # Identical horizontal grip travel and prestretch in the narrow and wide cases.
    x0, z0, nx, nz = 0, 250, 40, 6
    if case == "broad":
        nz = 24
    elif case == "front":
        x0, nx, nz = 90, 6, 30
    else:
        assert case == "strip"
    x, z = np.meshgrid(np.arange(nx + 1) * 10 - nx * 5, np.arange(nz + 1) * 10 - nz * 5)
    y0 = -210
    start = np.stack([x + x0, np.full_like(x, y0), z + z0], -1).reshape(-1, 3) * 0.001
    rest = start.copy()
    if case == "front":
        grip = abs(z.ravel()) == 5 * nz
        rest[:, 2] = 0.25 + (rest[:, 2] - 0.25) / 1.12
        y1 = -158 + 38 * (z.ravel() + 150) / 300
    else:
        grip = abs(x.ravel()) == 5 * nx
        rest[:, 0] /= 1.12
        y1 = -118
    path = np.repeat(start[None], END + 1, axis=0)
    path[:, :, 1] += load()[:, None] * (y1 - y0) * 0.001
    return path, rest, grid(nx, nz), grip
