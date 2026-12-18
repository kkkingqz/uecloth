"""Anny S exterior. One full Loop step, then sample a second step on the longest edges."""

import os
from pathlib import Path

import numpy as np


def edges(faces):
    directed = np.stack((faces, np.roll(faces, -1, axis=1)), axis=2).reshape(-1, 2)
    edges, inv, count = np.unique(
        np.sort(directed, axis=1), axis=0, return_inverse=True, return_counts=True
    )
    assert (count == 2).all()
    inv = inv.ravel()
    order = np.argsort(inv).reshape(-1, 2)
    np.testing.assert_array_equal(directed[order[:, 0]], directed[order[:, 1], ::-1])
    wings = np.roll(faces, 1, axis=1).ravel()[order]
    return edges, inv.reshape(-1, 3), wings


def loop(rows, ends, wings, selected, strength):
    # Each row is a convex combination of the original control points.
    neighbours = [[] for _ in rows]
    for a, b in ends:
        neighbours[a].append(b)
        neighbours[b].append(a)

    def mix(idx, weights):
        acc = {}
        for i, w in zip(idx, weights):
            for j, v in rows[i].items():
                acc[j] = acc.get(j, 0.0) + v * w
        return acc

    result = []
    for i, adj in enumerate(neighbours):
        n = len(adj)
        beta = strength * (0.625 - (0.375 + 0.25 * np.cos(2 * np.pi / n)) ** 2) / n
        result.append(mix([i, *adj], [1 - n * beta] + [beta] * n))
    for e in selected:
        result.append(
            mix(
                [*ends[e], *wings[e]],
                [0.5 - strength / 8, 0.5 - strength / 8, strength / 8, strength / 8],
            )
        )
    return result


def stencil(rows):
    count = np.array([len(r) for r in rows])
    start = np.r_[0, np.cumsum(count)].astype("u4")
    ids = np.fromiter((i for r in rows for i in r), dtype="i4")
    w = np.fromiter((v for r in rows for v in r.values()), dtype="f8")
    np.testing.assert_allclose(np.add.reduceat(w, start[:-1]), 1, atol=1e-12)
    return start, ids, w


def apply(mapping, x):
    start, ids, w = mapping
    return np.add.reduceat(x[ids] * w.reshape((-1,) + (1,) * (x.ndim - 1)), start[:-1], axis=0)


def split(faces, uv_faces, uv, edge_ids, new_id, v):
    # UV corners have their own indices. Each side of a seam keeps its own midpoint.
    mid = new_id[edge_ids]
    use = mid >= 0
    uv_pairs = np.stack((uv_faces, np.roll(uv_faces, -1, axis=1)), axis=2)
    pair, inv = np.unique(np.sort(uv_pairs[use], axis=1), axis=0, return_inverse=True)
    uv_mid = np.full_like(mid, -1)
    uv_mid[use] = len(uv) + inv.ravel()
    new_uv = np.vstack((uv, uv[pair].mean(axis=1)))
    corners = np.column_stack((faces, mid))
    texture = np.column_stack((uv_faces, uv_mid))
    out = []
    charts = []
    # Local columns are A B C AB BC CA. Rotate a partial split into canonical order.
    for k in range(4):
        idx = np.flatnonzero(use.sum(axis=1) == k)
        if not len(idx):
            continue
        rot = np.zeros(len(idx), int)
        if k == 1:
            rot = use[idx].argmax(axis=1)
        if k == 2:
            rot = (use[idx].argmin(axis=1) + 1) % 3
        cols = (rot[:, None] + np.arange(3)) % 3
        cols = np.column_stack((cols, cols + 3))
        rows = idx[:, None]
        geom = corners[rows, cols]
        tex = texture[rows, cols]

        def emit(tris, keep=slice(None), geom=geom, tex=tex):
            out.append(geom[keep][:, tris].reshape(-1, 3))
            charts.append(tex[keep][:, tris].reshape(-1, 3))

        if k == 0:
            emit([[0, 1, 2]])
        elif k == 1:
            emit([[0, 3, 2], [3, 1, 2]])
        elif k == 2:
            emit([[3, 1, 4]])
            a, _b, c, d, e = v[geom[:, :5]].transpose(1, 0, 2)
            first = np.sum((a - e) ** 2, axis=1) <= np.sum((d - c) ** 2, axis=1)
            emit([[0, 3, 4], [0, 4, 2]], first)
            emit([[0, 3, 2], [3, 4, 2]], ~first)
        else:
            emit([[0, 3, 5], [3, 1, 4], [5, 4, 2], [3, 4, 5]])
    return np.vstack(out), np.vstack(charts), new_uv


def refine(rig, strength=0.55):
    rest = rig["vertices_cm"]
    faces, texture, uv = rig["faces"], rig["uv_faces"], rig["uv"]
    rows = [{i: 1.0} for i in range(len(rest))]
    v = rest
    for stage in range(2):
        ends, edge_ids, wings = edges(faces)
        count = len(ends) if stage == 0 else len(rig["faces"]) // 2
        length = np.linalg.norm(v[ends[:, 0]] - v[ends[:, 1]], axis=1)
        selected = np.sort(np.argsort(-length, kind="stable")[:count])
        new_id = np.full(len(ends), -1)
        new_id[selected] = len(rows) + np.arange(count)
        rows = loop(rows, ends, wings, selected, strength)
        mapping = stencil(rows)
        v = apply(mapping, rest)
        faces, texture, uv = split(faces, texture, uv, edge_ids, new_id, v)
    assert len(faces) == len(rig["faces"]) * 5
    assert np.array_equal(np.unique(faces), np.arange(len(v)))
    assert texture.shape == faces.shape and texture.min() >= 0 and texture.max() < len(uv)
    e, _, _ = edges(faces)
    assert len(v) - len(e) + len(faces) == len(rest) - len(rig["faces"]) // 2
    print("surface", len(v), len(faces), len(e), "UV", len(uv), "stencil", len(mapping[1]), flush=True)
    return mapping, {"vertices_cm": v, "faces": faces, "uv_faces": texture, "uv": uv}


def transfer(rig, mapping, mesh):
    dense = {**rig, **mesh}
    for k in ("region_weights", "mobility", "target_mm", "clearance_mm"):
        dense[k] = apply(mapping, rig[k]).astype(rig[k].dtype)
    # Transfer bone contributions by bone ID, never by their order in a vertex's weight list.
    n = len(rig["vertices_cm"])
    weights = np.zeros((n, len(rig["labels"])))
    np.add.at(weights, (np.arange(n)[:, None], rig["indices"]), rig["weights"])
    full = np.column_stack([apply(mapping, w) for w in weights.T])
    slots = np.count_nonzero(full, axis=1).max()
    idx = np.argsort(-full, axis=1)[:, :slots]
    w = np.take_along_axis(full, idx, axis=1)
    dense["indices"] = idx
    dense["weights"] = (w / w.sum(1, keepdims=True)).astype("f")
    np.testing.assert_allclose(dense["weights"].sum(1), 1, atol=1e-6)
    np.testing.assert_allclose(dense["region_weights"].sum(1), 1, atol=1e-6)
    return dense


def bake(mapping, mesh, source):
    with np.load(source) as data:
        skin = data["skin"]
        core = data["core"]
        faces = mesh["faces"]
        result = np.empty((len(skin), len(mesh["vertices_cm"]), 3), "f")
        minimum = np.inf
        for t, x in enumerate(skin):
            result[t] = apply(mapping, x)
            a, b, c = result[t][faces].transpose(1, 0, 2)
            area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
            assert np.isfinite(area).all() and area.min() > 0
            minimum = min(minimum, area.min())
        print("frames", len(skin), "min area mm2", minimum * 5e5, flush=True)
        np.savez(
            "baked.npz",
            skin=result,
            core=core,
            faces=faces,
            core_faces=data["core_faces"],
            fps=data["fps"],
        )


if __name__ == "__main__":
    rig = dict(np.load(Path(os.environ["SF70"]) / "rig.npz"))
    mapping, mesh = refine(rig)
    np.savez_compressed("surface.npz", start=mapping[0], ids=mapping[1], weight=mapping[2], **mesh)
    np.savez_compressed("rig.npz", **transfer(rig, mapping, mesh))
    bake(mapping, mesh, Path(os.environ["JOINTS"]) / "baked.npz")
