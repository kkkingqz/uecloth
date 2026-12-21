"""Triangulate uecloth-pattern/1 in mm and join matched seam samples."""

import os, json
from pathlib import Path
import numpy as np
from scipy.spatial import Delaunay
from scipy.sparse.csgraph import connected_components
from scipy.sparse import coo_matrix
import shapely

root = Path(os.environ["patt"])
budget = {"W09": 6300, "W21": 8500, "W30": 13300, "W44": 7950, "W49": 9415}


def trace(edge):
    path = edge["path"]
    p = [path[0][1]]
    for cmd, *pts in path[1:]:
        if cmd == "line":
            p.extend(pts)
        else:
            assert cmd == "curve"
            t = np.linspace(0, 1, 401)[1:]
            s = 1 - t
            p.extend(np.column_stack([s**3, 3 * t * s**2, 3 * t**2 * s, t**3]) @ np.array([p[-1], *pts]))
    return np.array(p)


def sample(edge, n):
    a = trace(edge)
    d = np.r_[0, np.linalg.norm(np.diff(a, axis=0), axis=1).cumsum()]
    assert abs(d[-1] - edge["length_mm"]) < 0.15
    return np.stack([np.interp(np.linspace(0, d[-1], n + 1), d, x) for x in a.T], 1)[:-1]


def triangulate(loop, h):
    poly = shapely.Polygon(loop)
    assert poly.is_valid
    x, y, ex, ey = poly.bounds
    row, col = np.mgrid[0 : int((ey - y) / (0.866 * h)) + 1, 0 : int((ex - x) / h) + 1]
    q = np.stack([x + h * (col + 0.5 * (row % 2)), y + row * h * np.sqrt(0.75)], 2).reshape(-1, 2)
    inner = poly.buffer(-h * 0.67)
    uv = np.vstack([loop, q[shapely.contains_xy(inner, *q.T)]])
    tri = Delaunay(uv).simplices
    tri = tri[shapely.contains_xy(poly, *uv[tri].mean(1).T)]
    assert (len(uv) * 2 - 2 - len(loop)) == len(tri)
    edges = np.sort(np.stack([tri, np.roll(tri, -1, axis=1)], axis=2).reshape(-1, 2))
    e, c = np.unique(edges, axis=0, return_counts=True)
    assert {tuple(x) for x in e[c == 1]} == {
        tuple(sorted([i, (i + 1) % len(loop)])) for i in range(len(loop))
    }
    return uv, tri


def panels(data, h):
    pieces = data["pieces"]
    count = {
        k + "." + e["name"]: max(1, round(e["length_mm"] / h))
        for k, p in pieces.items()
        for e in p["edges"]
    }

    def length(edges):
        return sum(count[x] for x in edges)

    for seam in data["seams"]:
        a, b = seam["a"], seam["b"]
        if len(b) == 1:
            count[b[0]] = length(a)
        else:
            raise ValueError(seam)
    lookup = {}
    uv = []
    tri = []
    panel = []
    mass = []
    fabrics = json.load(open(root / "fabrics.json"))["fabrics"]
    for k, p in pieces.items():
        steps = {k + "." + e["name"]: sample(e, count[k + "." + e["name"]]) for e in p["edges"]}
        loop = np.concatenate(list(steps.values()))
        offset = sum(map(len, uv))
        i = 0
        for edge, coords in steps.items():
            lookup[edge] = offset + np.arange(i, i + len(coords) + 1) % len(loop)
            i += len(coords)
        q, t = triangulate(loop, h)
        uv.append(q)
        tri.append(t + offset)
        panel.extend([k] * len(q))
        area = np.abs(np.linalg.det(q[t[:, 1:]] - q[t[:, :1]])) * 0.5
        assert abs(area.sum() / p["area_mm2"] - 1) < 0.005
        mass.append(area * fabrics[p["fabric"]]["weight_g_m2"] * p["layers"] * 1e-9)

    def chain(edges):
        return np.r_[np.concatenate([lookup[e][:-1] for e in edges]), lookup[edges[-1]][-1]]

    a, b = np.concatenate([[chain(s["a"]), chain(s["b"])[::-1]] for s in data["seams"]], axis=1)
    uv = np.concatenate(uv)
    n = len(uv)
    _, labels = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False)
    return uv, np.concatenate(tri), labels, np.array(panel), np.concatenate(mass)


def construct(name, target=None):
    if target is None:
        target = budget[name]
    pattern = json.load(open(root / f"garments/{name}.json"))
    data = pattern["sizes"]["L"]
    h = np.sqrt(sum(p["area_mm2"] for p in data["pieces"].values()) / (0.433 * target))
    best = None
    for i in range(18):
        try:
            result = panels(data, h)
        except AssertionError:
            h *= 1 + (0.001 + 0.001 * i) * (-1) ** i
            continue
        err = len(result[1]) / target - 1
        if best is None or abs(err) < best[0]:
            best = abs(err), result
        if abs(err) < 0.0015:
            break
        h *= np.sqrt(1 + err)
    if best is None:
        panels(data, h)
        raise RuntimeError(name)
    uv, tri, labels, panel, mass = best[1]
    f = labels[tri[:, ::-1]]
    assert np.all(np.diff(np.sort(f), axis=1) > 0)
    directed = np.stack([f, np.roll(f, 1, axis=1)], 2).reshape(-1, 2)
    assert len(np.unique(directed, axis=0)) == len(directed)
    assert connected_components(coo_matrix((np.ones(len(directed)), directed.T)), directed=False)[0] == 1
    e, idx, count = np.unique(np.sort(directed), axis=0, return_counts=True, return_inverse=True)
    assert count.max() == 2
    delta = np.linalg.norm(uv[tri[:, ::-1]] - uv[np.roll(tri[:, ::-1], 1, axis=1)], axis=2)
    r = np.bincount(idx.ravel(), delta.ravel()) / count
    m = np.bincount(f.ravel(), np.repeat(mass / 3, 3))
    assert abs(m.sum() * 1000 / data["mass_g"] - 1) < 0.006
    print(name, len(f), len(m), m.sum() * 1000, r.min(), r.mean(), flush=True)
    np.savez(
        name + "_flat.npz",
        f=f,
        edges=e,
        rest=r / 1000,
        mass=m,
        uv=uv,
        labels=labels,
        panel=panel,
        tri=tri,
        fabric=pattern["main_fabric"],
    )
    return len(f)


if __name__ == "__main__":
    avg = np.mean([construct(name) for name in budget])
    print("mean", avg)
    assert abs(avg / 9093 - 1) < 0.005
