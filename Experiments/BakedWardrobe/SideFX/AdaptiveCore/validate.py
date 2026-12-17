"""Bind once, compare the same indices over all P0 poses."""

import ctypes as ct
import os
import sys
from pathlib import Path

import numpy as np
from model import compression, profile, read

base = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(base.parent), str(base / "BodyRig")]
from motions import CLIPS, table

lib = ct.CDLL("./audit.so")
lib.nearest.restype = lib.series.restype = None


def ptr(a):
    assert a.flags.c_contiguous and a.dtype in (np.float64, np.int32)
    return ct.c_void_p(a.ctypes.data)


def closest(v, f, p):
    v, f, p = [np.ascontiguousarray(a, dtype=t) for a, t in zip((v, f, p), ("d", "i", "d"))]
    d = np.empty(len(p))
    idx = np.empty(len(p), "i")
    weights = np.empty((len(p), 3))
    lib.nearest(len(f), ptr(f), ptr(v), len(p), ptr(p), ptr(d), ptr(idx), ptr(weights))
    return d, f[idx], weights


def geometry(v, f):
    a, b, c = v[f].transpose(1, 0, 2)
    norm = np.cross(b - a, c - a)
    area = np.linalg.norm(norm, axis=1)
    assert np.all(area > 1.0e-9)
    norm /= area[:, None]
    e = np.stack([f.ravel(), np.roll(f, 1, axis=1).ravel()], axis=1)
    key, count = np.unique(np.sort(e, axis=1), axis=0, return_counts=True)
    assert np.all(count == 2) and len(np.unique(e, axis=0)) == len(e)
    i, j = key.T
    labels = np.arange(len(v))
    while True:
        u, z = labels[i], labels[j]
        if np.array_equal(u, z):
            break
        np.minimum.at(labels, np.maximum(u, z), np.minimum(u, z))
        labels = labels[labels]
    order = np.argsort(e.min(1) * len(v) + e.max(1)) // 3
    cos = (norm[order[::2]] * norm[order[1::2]]).sum(1)
    angle = np.degrees(np.arccos(cos.clip(-1, 1)))
    return {
        "points": len(v),
        "triangles": len(f),
        "components": len(np.unique(labels)),
        "euler": len(v) - len(key) + len(f),
        "litres": np.linalg.det(v[f]).sum() / 6.0e6,
        "angle95": np.percentile(angle, 95),
        "angle_max": angle.max(),
    }


def weights(v, f, skin, source, smooth, steps):
    _, face, b = closest(*skin, v)
    full = np.einsum("ni,nij->nj", b, source[face]).clip(0)
    i, j = np.concatenate([f[:, [k, k - 1]] for k in range(3)]).T
    degree = np.bincount(i, minlength=len(v))
    for _ in range(steps):
        values = np.zeros_like(full)
        np.add.at(values, i, full[j])
        full = (1 - smooth) * full + smooth * values / degree[:, None]
    labels = np.argsort(-full, axis=1)[:, :9]
    values = np.take_along_axis(full, labels, axis=1)
    values /= values.sum(1, keepdims=True)
    return np.stack([labels, values], axis=2)


def combine(v, f, w):
    return np.ascontiguousarray(v, "d"), np.ascontiguousarray(f, "i"), np.ascontiguousarray(w, "d")


def joint_weights(d, source, v, original, dist, minimum):
    # Smooth through the limb around hinges only. Broad blending around the
    # entire body would wrongly couple neighbouring limbs to the torso.
    joints = dict(zip(d["labels"], 10 * d["bone_heads_cm"]))
    scale = (joints["neck01"][2] - joints["root"][2]) / 495

    def radial(name):
        return (
            np.minimum.reduce([np.linalg.norm(v - joints[name + side], axis=1) for side in (".L", ".R")])
            / scale
        )

    knee = radial("lowerleg01")
    elbow = radial("lowerarm01")
    blend = np.clip((135 - elbow) / 55, 0, 1)
    if not minimum:
        blend = np.maximum(blend, np.clip((160 - knee) / 60, 0, 1))

    def filtered(width):
        z = np.zeros((len(v), len(d["labels"])))
        r = np.sqrt((dist * 1.15) ** 2 + (width * scale) ** 2)
        lib.transfer.restype = None
        lib.transfer(
            len(source[0]), ptr(source[0]), ptr(source[2]), len(v), ptr(v), ptr(r), ptr(z), z.shape[1]
        )
        assert np.all(z.sum(1) > 0)
        return z / z.sum(1, keepdims=True)

    smooth = filtered(100.0)
    local = np.zeros_like(smooth)
    np.add.at(local, (np.arange(len(v))[:, None], original[:, :, 0].astype(int)), original[:, :, 1])
    if not minimum:
        hip = np.clip((joints["root"][2] + 125 * scale - v[:, 2]) / (65 * scale), 0, 1)[:, None]
        local = hip * filtered(40.0) + (1 - hip) * local
    full = local + (smooth - local) * blend[:, None]
    ids = np.argsort(-full, axis=1)[:, :9]
    w = np.take_along_axis(full, ids, axis=1)
    return np.stack([ids, w / w.sum(1, keepdims=True)], axis=2)


def verify_inside(v, f, query):
    gap = closest(v, f, query)[0]
    # At concave seams the closest face normal can give the wrong sign.
    # Resolve each negative sign and a seed with generalized winding.
    ids = np.unique(np.r_[0, np.flatnonzero(gap < 0)])
    v, f, points = (
        np.ascontiguousarray(v, "d"),
        np.ascontiguousarray(f, "i"),
        np.ascontiguousarray(query[ids], "d"),
    )
    winding = np.empty(len(points))
    lib.winding.restype = None
    lib.winding(len(f), ptr(f), ptr(v), len(points), ptr(points), ptr(winding))
    assert (winding > 0.9).all(), winding.min()
    return abs(gap)


def bind(body, hinges):
    folder = Path(body)
    d = read(body)
    skin = d["vertices_cm"] * 10, d["faces"]
    raw = np.zeros((len(skin[0]), len(d["labels"])))
    np.add.at(raw, (np.arange(len(raw))[:, None], d["indices"]), d["weights"])
    w = d["weights"].astype(float)
    w /= w.sum(1, keepdims=True)
    source = combine(*skin, np.stack([d["indices"], w], axis=2))
    baseline = np.load(Path(os.environ["SF70"]) / "rig.npz")
    np.testing.assert_array_equal(skin[1], baseline["faces"])
    np.testing.assert_array_equal(d["labels"], baseline["labels"])
    maps = dict(np.load(folder / "maps.npz"))
    # Original weights in material coordinates on homologous skin vertices.
    mobility = baseline["mobility"]
    np.testing.assert_allclose(
        maps["compression"], compression(d, profile())["compression"], atol=1.0e-6
    )
    meshes = []
    for name in ["Collider", "Minimum"]:
        a = np.load(folder / (name + ".npz"))
        v, f = a["v"], a["f"]
        meshes.append(combine(v, f, weights(v, f, skin, raw, 0.5, 3)))
    (v, f, w), (q, h, z) = meshes
    gap = verify_inside(*skin, v)
    min_gap = verify_inside(v, f, q)
    skin_depth = -closest(v, f, skin[0])[0]
    base_gap = verify_inside(*skin, q)
    if hinges:
        w = joint_weights(d, source, v, w, gap, False)
        z = joint_weights(d, source, q, z, base_gap, True)
        meshes = [combine(v, f, w), combine(q, h, z)]
    print(
        body, "gaps", gap.min(), min_gap.min(), base_gap.min(), "ranges", v.min(0), v.max(0), flush=True
    )
    rows = []
    for name in ("Unfiltered", "Collider", "Minimum"):
        a = np.load(folder / (name + ".npz"))
        stats = geometry(a["v"], a["f"])
        print(name, stats, flush=True)
        rows.append(dict(body=body, stage=name, **stats))
    table(folder / "geometry.csv", rows)
    regions = []
    for name, mask in zip(maps["regions"], maps["weights_compression"].T):
        selected = (mask > 0.5) & (maps["exclude"] < 0.5)
        if not selected.any():
            continue
        values = skin_depth[selected]
        regions.append(
            {
                "body": body,
                "region": name,
                "n": len(values),
                "ratio": profile()["compression"][name],
                "p05_mm": np.percentile(values, 5),
                "median_mm": np.median(values),
                "p95_mm": np.percentile(values, 95),
            }
        )
    table(folder / "depth.csv", regions)
    np.savez(
        folder / ("bound.npz" if hinges else "nearest.npz"),
        vertices_mm=v,
        faces=f,
        indices=w[:, :, 0].astype("i"),
        weights=w[:, :, 1],
        minimum_mm=q,
        minimum_faces=h,
        minimum_indices=z[:, :, 0].astype("i"),
        minimum_weights=z[:, :, 1],
        labels=d["labels"],
        mobility=mobility,
        compression=maps["compression"],
        depth_mm=skin_depth,
        margin=gap,
        minimum_margin=min_gap,
        minimum_skin=base_gap,
    )
    return source, meshes


def validate(body, hinges):
    skin, meshes = bind(body, hinges)
    folder = Path(body)
    lookup = {}
    poses = []
    rows = []
    for name in CLIPS:
        for frame, t in enumerate(
            np.load(Path(os.environ["P0"]) / body / (name + ".npz"))["transform_cm"]
        ):
            key = t.tobytes()
            if key not in lookup:
                lookup[key] = len(poses)
                poses.append(t)
            rows.append({"body": body, "clip": name, "frame": frame, "pose": lookup[key]})
    args = []
    for v, f, w in [skin, *meshes]:
        assert w.shape == (len(v), 9, 2)
        args.extend([len(v), len(f), ptr(f), ptr(v), ptr(w)])
    tr = np.ascontiguousarray(poses, "d")
    assert tr.shape[2:] == (3, 4)
    out = np.zeros((len(tr), 5), "i")
    print("poses", len(tr), flush=True)
    lib.series(len(tr), tr.shape[1], ptr(tr), *args, ptr(out))
    keys = ("self_pairs", "skin_pairs", "minimum_pairs", "minimum_skin_pairs", "minimum_self_pairs")
    for row in rows:
        row.update(dict(zip(keys, out[row["pose"]])))
    table(folder / ("poses.csv" if hinges else "nearest_poses.csv"), rows)
    clips = []
    for name in CLIPS:
        values = out[[row["pose"] for row in rows if row["clip"] == name]]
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
    table(folder / ("motions.csv" if hinges else "nearest_motions.csv"), clips)


if __name__ == "__main__":
    for body in sys.argv[1:]:
        for hinges in (False, True):
            validate(body, hinges)
