"""SF6.3. The skin has a compliant skirt around the prominence. All lengths in metres."""

import numpy as np

D = 24
SETTLE, MID, FIT, HELD = 42, 84, 126, 186


def grid(nx, ny):
    cells = []
    for j in range(ny):
        for k in range(nx):
            i = j * (nx + 1) + k
            a, b = i + nx + 1, i + nx + 2
            cells.extend([[i, i + 1, b], [i, b, a]] if (j + k) % 2 else [[i, i + 1, a], [i + 1, b, a]])
    return np.array(cells, "i")


def body():
    v = np.linspace(-1, 1, D + 1)
    x, y = np.meshgrid(v, v)
    z = 0.008 + 0.072 * ((1 - x * x) * (1 - y * y)) ** 2
    p = np.vstack([np.stack([0.12 * x, 0.12 * y, z], -1).reshape(-1, 3), [0.0, 0.0, 0.0]])
    top = grid(D, D)
    # Close the immobile perimeter with a stationary fan behind the free surface.
    edges = {(int(i), int(j)) for t in top for i, j in zip(t, np.roll(t, -1))}
    cap = [[j, i, len(p) - 1] for i, j in sorted(edges) if (j, i) not in edges]
    f = np.vstack([top, cap]).astype("i")
    assert len(cap) == 4 * D and (p[np.array(cap)[:, :2], 2] <= 0.0080001).all()
    return p, None, np.arange(len(p)), f


def config(case):
    mode, *extra = case.split("_")
    assert mode in ("belt", "wrap", "front")
    cfg = {
        "mode": mode,
        "stretch": 1.16,
        "static": 2.0,
        "dynamic": 0.1,
        "gravity": -9.81,
        "k": 1.0,
        "bend": -5,
        "density": 0.10,
        "shallow": False,
        "tet": False,
        "still": True,
        "friction": True,
        "substeps": 3,
        "height": 0.020,
        "pull": 60,
    }
    for flag in extra:
        cfg.update(
            {
                "long": {"long": True},
                "moving": {"still": False},
                "grip": {"static": 8.0},
                "slick": {"friction": False},
                "damped": {"dynamic": 0.9},
                "fast": {"pull": 30},
                "ease": {"stretch": 1.03},
                "fine": {"substeps": 6},
                "iterations": {"iterations": 180},
                "elastic": {"fabric_exp": 2},
                "round": {"bend": -4},
            }[flag]
        )
    return cfg


def garment(cfg):
    mode = cfg["mode"]
    nx, ny = {"belt": (28, 6), "front": (10, 42 if cfg.get("long") else 28), "wrap": (28, 28)}[mode]
    x, y = np.meshgrid(np.linspace(-nx, nx, nx + 1) * 0.005, np.linspace(-ny, ny, ny + 1) * 0.005)
    start = np.stack([x, y, np.full_like(x, 0.118)], -1).reshape(-1, 3)
    rest = start.copy()
    if mode != "front":
        rest[:, 0] /= cfg["stretch"]
    if mode != "belt":
        rest[:, 1] /= cfg["stretch"]
    edges = (np.abs(start[:, :2]) > (0.209 if cfg.get("long") else 0.139)).any(1)
    return start, rest, grid(nx, ny), edges


def ease(t):
    u = max(0.0, min(1.0, t))
    return u * u * (3 - 2 * u)


def end(cfg):
    return HELD + (0 if cfg["still"] else cfg["pull"] + 18)


def target(cfg, start, edges, i, still):
    p = start.copy()
    mid = (0.081 + cfg["height"]) / 2
    level = (
        0.118
        + (mid - 0.118) * ease((i - SETTLE) / (MID - SETTLE))
        + (cfg["height"] - mid) * ease((i - MID) / (FIT - MID))
    )
    p[edges, 2] = level + (0.135 - cfg["height"]) * ease((i - end(cfg)) / 30)
    if not still:
        p[edges, 1] += 0.06 * ease((i - HELD) / cfg["pull"])
    return p
