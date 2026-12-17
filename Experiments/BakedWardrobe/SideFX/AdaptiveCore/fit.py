"""Offline trial. Add a rest-pose clearance reserve only where articulation needs it."""

import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from motions import skinner
from validate import (
    CLIPS,
    closest,
    combine,
    geometry,
    lib,
    ptr,
    read,
    table,
    verify_inside,
)

lib.locate.restype = None


def hits(a, b):
    v, f = a
    q, g = b
    count = np.zeros(len(f), "i")
    lib.locate(len(f), ptr(f), ptr(v), len(g), ptr(g), ptr(q), ptr(count))
    return np.unique(f[count > 0])


def pose(v, f, w, t):
    return np.ascontiguousarray(
        skinner({"indices": w[:, :, 0].astype(int), "weights": w[:, :, 1]}, v)(t)
    ), f


def process(body):
    folder = Path(body)
    d = read(body)
    skin = combine(d["vertices_cm"] * 10, d["faces"], np.stack([d["indices"], d["weights"]], axis=2))
    z = np.load(folder / "bound.npz")

    def model(k):
        return combine(
            z[k + "mm" if k else "vertices_mm"],
            z[k + "faces"],
            np.stack([z[k + "indices"], z[k + "weights"]], axis=2),
        )

    v, f, w = model("")
    q, h, u = model("minimum_")
    n = len(v)
    _gap, tri, bary = closest(q, h, v)
    anchor = np.einsum("ij,ijk->ik", bary, q[tri])
    # A local change of depth should not change nearby bone attachment.
    i, j = np.concatenate([f[:, [k, k - 1]] for k in range(3)]).T
    deg = np.bincount(i, minlength=n)
    matrices = {
        nm: np.load(Path(os.environ["P0"]) / body / (nm + ".npz"))["transform_cm"].astype("d")
        for nm in CLIPS
    }
    test = np.concatenate(
        [matrices[k][[48, 58, 68, 78, 90]] for k in ("elbow", "squat", "sit", "leg_out")]
    )
    test[:, :, :, 3] *= 10
    skins = [pose(*skin, t) for t in test]
    alpha = np.zeros(n)
    history = []
    example = None
    relax = np.zeros_like(v)
    for step in range(15):
        # Diffuse offsets as vectors. Blending just their lengths leaves
        # creases where the nearest core region changes abruptly.
        offset = alpha[:, None] * (anchor - v)
        for _ in range(5):
            acc = np.zeros_like(offset)
            np.add.at(acc, i, offset[j])
            offset = 0.6 * offset + 0.4 * acc / deg[:, None]
        weight = np.clip((alpha - 0.30) / 0.18, 0, 1)[:, None]
        p = v + offset * (1 - weight) + weight * alpha[:, None] * (anchor - v) + relax
        fold = np.zeros(n)
        active = np.zeros(n)
        total = np.zeros(2, int)
        for t, other in zip(test, skins):
            a = pose(p, f, w, t)
            self_hit = hits(a, a)
            outside = hits(a, other)
            active[outside] = 1
            fold[self_hit] = 1
            total += [len(self_hit), len(outside)]
        print(body, step, total, alpha.max(), (alpha > 0.01).sum(), flush=True)
        history.append(
            {
                "step": step,
                "body": body,
                "self_points": total[0],
                "skin_points": total[1],
                "peak": alpha.max(),
                "affected": (alpha > 0.01).sum(),
            }
        )
        score = total[0] * 5 + total[1]
        if example is None or score < example[0]:
            example = (score, p, alpha.copy(), step)
        if not np.any(active) and not np.any(fold):
            break
        if fold.any():
            # Relax the specific folded ring in the rest shape, not in the posed frame.
            acc = np.zeros_like(v)
            np.add.at(acc, i, p[j])
            amount = 0.42 * fold + 0.28 * np.bincount(i, weights=fold[j], minlength=n) / deg
            relax += amount[:, None] * (acc / deg[:, None] - p)
        if not active.any():
            continue
        # Spread the adjustment on the shell graph to avoid sharp dents.
        inc = active.copy()
        for _ in range(5):
            inc = np.maximum(
                inc, 0.74 * np.maximum.reduceat(inc[j[np.argsort(i)]], np.r_[0, deg.cumsum()[:-1]])
            )
        alpha = np.minimum(alpha + 0.105 * inc, 0.72)
        for _ in range(3):
            alpha = 0.66 * alpha + 0.34 * np.bincount(i, weights=alpha[j], minlength=n) / deg
    _, p, alpha, step = example
    table(folder / "fitting.csv", history)
    stats = geometry(p, f)
    margin = verify_inside(*skin[:2], p)
    support = verify_inside(p, f, q)
    depth = -closest(p, f, skin[0])[0]
    table(
        folder / "reserve_geometry.csv",
        [dict(body=body, step=step, skin_mm=margin.min(), minimum_mm=support.min(), **stats)],
    )
    print(body, "choice", step, stats, flush=True)
    np.savez(
        folder / "Reserve.npz",
        v=p,
        f=f,
        alpha=alpha,
        step=step,
        margin=margin,
        minimum_margin=support,
        depth_mm=depth,
        indices=w[:, :, 0].astype("i"),
        weights=w[:, :, 1],
        labels=d["labels"],
    )
    tr = np.ascontiguousarray(np.concatenate(list(matrices.values())))
    unique, ix = np.unique(tr.reshape(len(tr), -1), axis=0, return_inverse=True)
    tr = np.ascontiguousarray(unique.reshape(-1, *tr.shape[1:]))
    args = []
    for vertices, faces, weights in [skin, (p, f, w), (q, h, u)]:
        args.extend([len(vertices), len(faces), ptr(faces), ptr(vertices), ptr(weights)])
    out = np.zeros((len(tr), 5), "i")
    lib.series(len(tr), tr.shape[1], ptr(tr), *args, ptr(out))
    rows = []
    clips = []
    start = 0
    keys = ("self_pairs", "skin_pairs", "minimum_pairs", "minimum_skin_pairs", "minimum_self_pairs")
    for name, clip in matrices.items():
        frames = ix[start : start + len(clip)]
        start += len(frames)
        values = out[frames]
        for frame, row in enumerate(values):
            rows.append(dict(body=body, clip=name, frame=frame, **dict(zip(keys, row))))
        counts = (values > 0).sum(0)
        clips.append(
            dict(
                body=body,
                clip=name,
                frames=len(values),
                **dict(zip(keys, counts)),
                peaks=" ".join(map(str, values.max(0))),
            )
        )
        if counts.any():
            print(name, counts, values.max(0), flush=True)
    table(folder / "reserve_poses.csv", rows)
    table(folder / "reserve_motions.csv", clips)


if __name__ == "__main__":
    for body in sys.argv[1:]:
        process(body)
