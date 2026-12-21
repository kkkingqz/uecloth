"""Build a pose-independent set of rigid spheres and evaluate it against P0."""

import ctypes as ct
import sys
from itertools import groupby
from pathlib import Path

import numpy as np
from maps import config, fields
from motions import CLIPS, FPS, read_body, skinner, table


def timeline(folder):
    lookup = {}
    poses = []
    rows = []
    for clip in CLIPS:
        for frame, t in enumerate(np.load(folder / (clip + ".npz"))["transform_cm"]):
            key = t.tobytes()
            if key not in lookup:
                lookup[key] = len(poses)
                poses.append(t)
            rows.append({"clip": clip, "frame": frame, "pose": lookup[key]})
    table(Path("timeline.csv"), rows)
    return np.array(poses), rows


def candidates(top, s, m):
    p = s["vertices_cm"].astype(float)
    f = top["faces"]
    a, b, c = p[f].transpose(1, 0, 2)
    normal = np.zeros_like(p)
    for k in f.T:
        np.add.at(normal, k, np.cross(b - a, c - a))
    normal /= np.maximum(1e-12, np.linalg.norm(normal, axis=1, keepdims=True))
    dep = m["target_mm"] * 0.1
    x, _, z = p.T
    # Distinct radii for the thin limbs and torso. Joint centres also follow the bones.
    radius = np.where(abs(x) > 19, np.where(abs(x) > 30, 1.0, 1.55), np.where(z < -14, 1.65, 3.5))
    sample = p - normal * (radius + dep + 0.15)[:, None]
    active = np.flatnonzero(m["region_weights"][:, 1:].max(axis=1) > 0)
    _, ind = np.unique(np.rint(sample[active] / 1.35), axis=0, return_index=True)
    ids = active[ind]
    starts = sample[ids].tolist()
    radii = radius[ids].tolist()
    weights = top["weights"][ids].tolist()
    indices = top["indices"][ids].tolist()
    labels = list(top["labels"])
    for j, name in enumerate(labels):
        if not name.startswith(
            (
                "spine",
                "pelvis",
                "upperleg",
                "lowerleg",
                "upperarm",
                "lowerarm",
                "shoulder",
                "clavicle",
                "neck01",
                "foot",
                "wrist",
            )
        ):
            continue
        i = top["parents"][j]
        if i < 0:
            continue
        a, b = s["bone_heads_cm"][[i, j]]
        for u in np.arange(0, 1, 1 / max(1, np.linalg.norm(b - a))):
            starts.append(a + (b - a) * u)
            radii.append(7.0 if name.startswith(("spine", "pelvis", "neck")) else 3.5)
            weights.append([1.0] + [0.0] * (top["weights"].shape[1] - 1))
            indices.append([i] + [0] * (top["indices"].shape[1] - 1))
    centres = np.array(starts)
    r = np.array(radii)
    for start in range(0, len(r), 48):
        sl = slice(start, start + 48)
        bound = np.linalg.norm(centres[sl, None] - p, axis=2) - dep
        r[sl] = np.minimum(r[sl], bound.min(1))
    keep = r >= 0.45
    return centres[keep], r[keep], np.array(indices)[keep], np.array(weights)[keep]


def ptr(a):
    assert a.flags.c_contiguous and a.dtype in (np.float64, np.int32)
    return ct.c_void_p(a.ctypes.data)


def main(folder):
    top, s = read_body(folder)
    m = fields(top, s, config())
    p = s["vertices_cm"].astype(float)
    f = np.ascontiguousarray(top["faces"], dtype=np.int32)
    poses, rows = timeline(folder)
    lib = ct.CDLL("./clearance.so")
    for fn in (lib.winding, lib.distances, lib.gap):
        fn.restype = None
    rest, r, ids, w = candidates(top, s, m)
    wind = np.empty(len(r))
    lib.winding(len(f), ptr(f), ptr(p), len(r), ptr(rest), ptr(wind))
    ok = wind > 0.9
    rest, r, ids, w = (a[ok] for a in (rest, r, ids, w))
    print("rest candidates", len(r), "poses", len(poses), flush=True)
    skin = skinner(top, p)
    hard = skinner({"indices": ids, "weights": w}, rest)
    centres = np.ascontiguousarray([hard(t) for t in poses])
    dist = np.empty(centres.shape[:2])
    cache = np.lib.format.open_memmap("skin_cm.npy", "w+", float, (len(poses), *p.shape))
    for i, t in enumerate(poses):
        cache[i] = skin(t)
    np.testing.assert_allclose(cache[0], p, atol=1e-5)
    lib.distances(len(f), ptr(f), len(p), len(r), len(poses), ptr(cache), ptr(centres), ptr(dist))
    r = np.minimum(r, dist.min(0) - 0.4)
    ok = r >= 0.45
    rest, r, ids, w = (a[ok] for a in (rest, r, ids, w))
    centres = np.ascontiguousarray(centres[:, ok])
    print("sphere count", len(r), flush=True)
    clear = (dist[:, ok] - r).min(1) * 10
    assert clear.min() >= 3.99999
    depth = np.empty(len(p))
    lib.gap(len(p), len(r), ptr(p), ptr(rest), ptr(r), ptr(depth))
    depth *= 10
    assert np.all(depth >= m["target_mm"] - 1e-4)
    zones = []
    for j, name in enumerate(m["zones"]):
        mask = m["region_weights"][:, j] > 0.5
        d = depth[mask]
        zones.append(
            dict(
                region=name,
                dominant_points=len(d),
                peak=round(float(m["mobility"][mask].max()), 3) if len(d) else "",
                target_mm=config()[name]["depth_mm"],
                **{
                    k: round(v, 2)
                    for k, v in zip(("p05_mm", "median_mm", "p95_mm"), np.percentile(d, [5, 50, 95]) if len(d) else [])
                },
            )
        )
    table(Path("depth.csv"), zones)
    clips = []
    for name, group in groupby(rows, key=lambda row: row["clip"]):
        index = [row["pose"] for row in group]
        clips.append(
            {
                "clip": name,
                "frames": len(index),
                "poses": len(set(index)),
                "min_mm": round(clear[index].min(), 4),
                "at_frame": int(np.argmin(clear[index])),
            }
        )
    table(Path("clearance.csv"), clips)
    np.savez_compressed(
        "rig.npz",
        **top,
        **s,
        **m,
        clearance_mm=depth,
        core_rest_cm=rest,
        core_indices=ids,
        core_weights=w,
        core_radius_cm=r,
        core_cm=centres,
        transform_cm=poses,
        lookup=[row["pose"] for row in rows],
        fps=FPS,
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
