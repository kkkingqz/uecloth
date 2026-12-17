"""Single size elastic bandeau, metres in the same Z-up coordinates as P1.3."""

import numpy as np

N, ROWS = 96, 7
END = 132


def shift(i):
    # Seam lift, return through the start, twist, unwind, settle.
    f = np.array([0, 30, 48, 58, 76, 94, 104, 122, END])
    k = min(len(f) - 2, np.searchsorted(f[1:], np.clip(i, 0, END)))
    u = (i - f[k]) / (f[k + 1] - f[k])
    a = np.array([[0, 0], [0, 0], [22, 0], [22, 0], [0, 0], [0, 20], [0, 20], [0, 0], [0, 0]])
    return (a[k] + (a[k + 1] - a[k]) * (u * u * (3 - 2 * u))) * 0.001


def surface(ring):
    p = np.array([[x, y, z] for z in np.linspace(0.225, 0.285, ROWS) for x, y in ring])
    faces = []
    for j in range(ROWS - 1):
        for i in range(N):
            a = j * N + i
            b = j * N + (i + 1) % N
            faces.extend([[a, b, b + N], [a, b + N, a + N]])
    return p, np.array(faces, "i")


def garment(body, supported=False, lower=False):
    # Sample the convex envelope of the torso with 7 mm clearance.
    z = body[0, :, 2]
    torso = (abs(z - 0.255) < 0.046) & (np.linalg.norm(body[90] - body[0], axis=1) < 0.041)
    points = body[0, torso, :2] - [0, -0.065]
    a = np.arange(720) * 2 * np.pi / 720
    dirs = np.column_stack([np.cos(a), np.sin(a)])
    limits = (points @ dirs.T).max(0) + 0.007
    radial = (limits[None, :] / np.maximum(dirs @ dirs.T, 1e-6)).min(1)
    loop = dirs * radial[:, None]
    loop = np.vstack([loop, loop[0]])
    arc = np.r_[0, np.linalg.norm(np.diff(loop, axis=0), axis=1).cumsum()]
    ring = np.stack([np.interp(np.arange(N) * arc[-1] / N, arc, v) for v in loop.T], axis=1) + [
        0,
        -0.065,
    ]
    start, tri = surface(ring)
    ang = np.arange(N) * 2 * np.pi / N
    rest, _ = surface(0.810 / (2 * np.pi) * np.column_stack([np.cos(ang), np.sin(ang)]))
    grip = (abs(start[:, 0]) > 0.145) & (abs(start[:, 1] + 0.065) < 0.006)
    assert grip.sum() == 2 * ROWS, start[grip]
    if supported:
        grip |= (start[:, 2] > 0.284) & (start[:, 1] < -0.19) & (abs(abs(start[:, 0]) - 0.085) < 0.009)
        assert grip.sum() == 2 * ROWS + 4
    if lower:
        grip |= (start[:, 2] < 0.226) & (start[:, 1] < -0.19) & (abs(abs(start[:, 0]) - 0.085) < 0.009)
        assert grip.sum() == 2 * ROWS + 8
        start[:, 2] -= 0.032
    return start, rest, tri, grip


def target(start, grip, i, press=0.0):
    p = start.copy()
    lift, twist = shift(i)
    p[grip, 2] += lift
    side = grip & (start[:, 1] > -0.14)
    p[side, 1] += np.sign(start[side, 0]) * twist
    p[grip & ~side, 0] += twist
    u = min(1.0, max(0.0, i / 22))
    p[grip & ~side & (start[:, 2] < 0.20), 1] += press * u * u * (3 - 2 * u)
    return p


def inputs(body, variant):
    lower = variant.startswith("sling_")
    supported = lower or variant.startswith("top_")
    press = (0.016 if variant.endswith("shallow") else 0.032) if lower else 0.0
    return (*garment(body, supported, lower), press)
