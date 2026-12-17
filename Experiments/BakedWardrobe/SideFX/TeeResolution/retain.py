"""Offline SF5 diagnostic. Preserve extra edge points around intersections in a recorded clip."""

import ctypes as ct
import sys
from pathlib import Path

import numpy as np
from common import Metric, norm, table


def topology(base, dense, marked):
    # P1.5 assigns the three midpoints to child 3, in AB BC CA order.
    mid = dense.tri.reshape(-1, 4, 3)[:, 3]
    keep = np.zeros(len(dense.form), bool)
    keep[: len(base.form)] = True
    keep[mid[marked]] = True
    pieces = []
    for k, extra in enumerate(mid):
        count = keep[extra].sum()
        if not count:
            pieces.append((k, 0, 1, 2))
        elif count == 3:
            for face in [(0, 3, 5), (3, 1, 4), (5, 4, 2), (3, 4, 5)]:
                pieces.append((k, *face))
        else:
            # Rotate so the first edge is split, and the last one isn't.
            a = next(i for i in range(3) if keep[extra[i]] and not keep[extra[i - 1]])
            b, c = (a + 1) % 3, (a + 2) % 3
            if count == 1:
                pieces.extend([(k, a, a + 3, c), (k, a + 3, b, c)])
            else:
                pieces.extend([(k, a + 3, b, b + 3), (k, a, a + 3, b + 3), (k, a, b + 3, c)])
    pieces = np.array(pieces)
    parent = pieces[:, 0]
    where = parent[:, None], pieces[:, 1:]
    orig = np.column_stack((base.tri, mid))[where]
    ids, ix = np.unique(orig, return_inverse=True)
    np.testing.assert_array_equal(ids, np.flatnonzero(keep))
    tri = np.ascontiguousarray(ix.reshape(-1, 3), dtype="i")
    uv = base.uv
    local = np.concatenate((uv, (uv + np.roll(uv, -1, axis=1)) * 0.5), axis=1)[where]
    local -= local[:, :1]
    area = np.linalg.det(local[:, 1:])
    assert area.min() > 0
    np.testing.assert_allclose(np.bincount(parent, weights=area), np.linalg.det(uv[:, 1:]))
    edges = np.sort(np.stack([tri, np.roll(tri, -1, axis=1)], 2).reshape(-1, 2), 1)
    e, n = np.unique(edges, axis=0, return_counts=True)
    assert n.max() == 2 and len(ids) - len(e) + len(tri) == -2
    # Only edges of the four original openings may be boundary edges.
    boundary = ids[e[n == 1]]
    mid_lookup = {tuple(e): i + len(base.form) for i, e in enumerate(base.edges)}
    expected = []
    for i, j in base.rim:
        idx = mid_lookup[(i, j)]
        expected.extend([(i, idx), (j, idx)] if keep[idx] else [(i, j)])
    assert set(map(tuple, boundary)) == set(expected)
    return ids, tri, parent, local


def scan(tri, x, body, faces, limit):
    lib = ct.CDLL(str(Path("skin.so").resolve()))
    count, ptr = ct.c_int, ct.c_void_p
    lib.locate.argtypes = [count, ptr, ptr, count, ptr, ptr, ptr]
    lib.folded.argtypes = [count, ptr, ptr, ptr]
    assert tri.dtype == faces.dtype == np.int32 and tri.flags.c_contiguous and faces.flags.c_contiguous
    assert x.dtype == body.dtype == np.float64 and x.flags.c_contiguous and body.flags.c_contiguous
    flagged = np.zeros(len(tri), np.int32)
    rows = []
    for i, v in enumerate(x):
        p = body[max(0, i - 30)]
        dest = flagged if i < limit else np.zeros_like(flagged)
        hits = lib.locate(
            len(tri),
            tri.ctypes.data,
            v.ctypes.data,
            len(faces),
            faces.ctypes.data,
            p.ctypes.data,
            dest.ctypes.data,
        )
        folds = lib.folded(len(tri), tri.ctypes.data, v.ctypes.data, dest.ctypes.data)
        rows.append({"index": i, "hits": hits, "folds": folds})
    return rows, flagged > 0


if __name__ == "__main__":
    p0, p3 = map(Path, sys.argv[1:3])
    base = Metric(p0)
    dense = Metric(Path("dense"))
    data = np.load(p3 / "S/input.npz")
    skin = np.ascontiguousarray(data["body"].astype("f").astype(float) * 100)
    faces = np.ascontiguousarray(data["faces"], "i")
    full = np.load("dense/shirt_cm.npy")
    marked = np.zeros(len(base.tri), bool)
    history = []
    holdout = "--holdout" in sys.argv
    out = Path("first_half" if holdout else "retained")
    (out / "patterns").mkdir(exist_ok=True, parents=True)
    while True:
        ids, tri, parent, local = topology(base, dense, marked)
        x = np.ascontiguousarray(full[:, ids])
        rows, bad = scan(tri, x, skin, faces, 121 if holdout else 211)
        parents = np.unique(parent[bad])
        stats = {
            "up_hits": sum(r["hits"] > 0 for r in rows[30:121]),
            "up_folds": sum(r["folds"] > 0 for r in rows[30:121]),
            "iteration": len(history),
            "points": len(ids),
            "faces": len(tri),
            "marked": int(marked.sum()),
            "defective_parents": len(parents),
            "hits": sum(r["hits"] > 0 for r in rows[30:]),
            "folds": sum(r["folds"] > 0 for r in rows[30:]),
            "settle_bad": sum(bool(r["hits"] or r["folds"]) for r in rows[:30]),
        }
        print(stats, flush=True)
        history.append(stats)
        table(Path("holdout.csv" if holdout else "retention.csv"), history)
        if not bad.any() or marked[parents].all():
            break
        marked[parents] = True
    if holdout:
        sys.exit(0)
    np.savez(
        out / "patterns/G1.npz",
        faces=tri,
        form_cm=dense.form[ids],
        rest_uv_cm=local,
        support=base.support,
    )
    np.savez(out / "mapping.npz", ids=ids, parent=parent)
    np.save(out / "shirt_cm.npy", x)
    g = Metric(out)
    removed = ~np.isin(np.arange(len(base.form), len(dense.form)), ids)
    for i, (v, r) in enumerate(zip(x, rows)):
        ratio, over, _ = g.limits(v)
        r.update(
            ratio=ratio,
            over=over,
            chord_max_mm=norm(full[i, len(base.form) :] - v[base.edges].mean(1))[removed].max(initial=0)
            * 10,
        )
    table(out / "frames.csv", rows)
