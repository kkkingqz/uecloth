"""One flared skirt, interchangeable upper openings. Coordinates in metres with Z up."""

import numpy as np
from textile import END, grid

AROUND, ROWS = 104, 26
OPENING = {
    "wide": 1120,
    "hip": 950,
    "smooth": 950,
    "waist": 800,
    "band": 950,
    "firm": 800,
    "light": 800,
    "tape": 800,
}


def skirt(name):
    # A 300 mm free panel, 48 mm waistband and transition below it.
    a = np.arange(AROUND) * 2 * np.pi / AROUND
    uv = np.stack([1.45 * np.cos(a), np.sin(a)], axis=1)
    perimeter = np.linalg.norm(np.roll(uv, -1, axis=0) - uv, axis=1).sum()
    normal = np.arange(360) * np.pi / 180
    axis = np.stack([np.cos(normal), np.sin(normal)])
    with np.load("../strip_fast/trajectory.npz") as d:
        skin = d["x"][30, : len(d["ids"])].astype(float) * 1000
    pattern = []
    start = []
    for h in np.linspace(110, -190, ROWS):
        # All hems and rows below z=14 are identical, and every row is unpinned.
        length = (
            1120 + 120 * max(0, 14 - h) / 204 + (OPENING[name] - 1120) * np.clip((h - 14) / 48, 0, 1)
        )
        ray = uv * (length / perimeter)
        pattern.append(np.c_[ray, np.full(AROUND, h)])
        center = np.array([0.0, np.interp(h, [-190, -60, 110], [-47, -18, -50])])
        mask = (abs(skin[:, 2] - h) < 8) & (abs(skin[:, 0]) < 260)
        support = ((skin[mask, :2] - center) @ axis).max(0) + 6
        scale = (support / np.maximum(ray @ axis, 1.0e-8)).min(1)
        # Give the opened garment clearance without altering its rest lengths.
        hull = ray * scale[:, None]
        hull *= max(1, length / np.linalg.norm(hull - np.roll(hull, 1, 0), axis=1).sum())
        start.append(np.c_[hull + center, np.full(AROUND, h)])
    v = np.vstack(start) * 0.001
    rest = np.vstack(pattern) * 0.001
    ids = np.arange(len(v)).reshape(ROWS, AROUND)
    f = np.c_[ids, ids[:, 0]].ravel()[grid(AROUND, ROWS - 1)][:, ::-1].astype("i")
    return np.repeat(v[None], END + 1, 0), rest, f, np.zeros(len(v), bool)
