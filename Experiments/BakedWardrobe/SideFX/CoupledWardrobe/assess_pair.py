"""Compare the loaded and unloaded pressure shell in matching poses. Distances in mm."""

import json
import os
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(d / p) for p in ("DenseCompression", "../Tee")]
from audit_press import FIELDS
from common import Metric
from diagnose import check, rig, table, volume


def norm(v):
    return np.linalg.norm(v, axis=-1)


def shirt_marks(ids):
    # Ten material points, selected by the same rule and patch as SF6.4.
    ref = np.load(Path(os.environ["SF64"]) / "S_grip/trajectory.npz")
    base = np.load(Path(os.environ["P13"]) / "S/input.npz")["body"][0]
    patch = ref["ids"][ref["free"]]
    marks = []
    for side in (-1, 1):
        group = patch[base[patch, 0] * side > 0]
        marks.extend(group[np.argsort(base[group, 1])[:5]])
    where = np.searchsorted(ids, marks)
    np.testing.assert_array_equal(ids[where], marks)
    assert np.max(norm(base[marks] * 1000 - rig["vertices_cm"][marks] * 10)) < 6
    return where


def nearest(points, cloth, f, rest):
    # Search exact closest face / segment. Barycentric weights give the textile coordinate.
    radius = norm(points[:, None] - cloth).min(1).max() + 1e-5
    tris = cloth[f]
    keep = ((tris.max(1) >= points.min(0) - radius) & (tris.min(1) <= points.max(0) + radius)).all(1)
    a, b, c = tris[keep].transpose(1, 0, 2)
    u, v = b - a, c - a
    w = points[:, None] - a

    def dot(x, y):
        return np.sum(x * y, axis=-1)

    aa, bb, cc = dot(u, u), dot(u, v), dot(v, v)
    det = aa * cc - bb * bb
    i = (cc * dot(w, u) - bb * dot(w, v)) / np.maximum(det, 1e-15)
    j = (aa * dot(w, v) - bb * dot(w, u)) / np.maximum(det, 1e-15)
    weights = np.stack([1 - i - j, i, j], axis=2)
    dist = norm(w - i[..., None] * u - j[..., None] * v)
    dist[(weights.min(2) < 0) | (det[None] < 1e-15)] = np.inf
    for k in range(3):
        start = tris[keep, k]
        edge = tris[keep, (k + 1) % 3] - start
        rel = points[:, None] - start
        t = np.clip(dot(edge, rel) / np.maximum(dot(edge, edge), 1e-15), 0, 1)
        alt = norm(rel - t[..., None] * edge)
        use = alt < dist
        weights[use] = 0
        weights[:, :, k][use] = 1 - t[use]
        weights[:, :, (k + 1) % 3][use] = t[use]
        dist[use] = alt[use]
    pick = dist.argmin(1)
    pos = np.arange(len(points)), pick
    return dist[pos], dot(weights[pos], rest[f[keep][pick], 2])


def measure(name):
    tee = name == "tee"
    folder = Path(name)
    control = Path("bare") if tee else Path(os.environ["CONTACT"]) / "inertia"
    for case in (folder, control):
        assert json.loads((case / "exit.json").read_text())["exit"] == 0
        assert json.loads((case / "audit.json").read_text())["counts"]["pressure"] == 1
    track = np.load("lift_targets.npz" if tee else "targets.npz")
    p, c, index, mat = [track[k] for k in ("p", "c", "index", "m")]
    n = len(mat)
    src = np.load(folder / "trajectory.npz")
    ids = src["ids"].astype("i")
    geom = np.load(folder / "garment.npz")
    start = int(geom["n"])
    bare = np.load(control / "trajectory.npz")
    for k in ("ids", "faces", "mobility", "stiffness", "mass"):
        np.testing.assert_allclose(src[k], bare[k], rtol=1e-6)
    unloaded = bare["x"]
    full = src["x"]
    assert unloaded.shape == (n, start, 3) and full.shape == (n, start + len(geom["rest"]), 3)
    assert not geom["grip"].any() and np.isfinite(full).all()
    shell = src["faces"]
    body = full[:, : len(ids)]
    cloth = full[:, start:].astype(float) * 1000
    tri = np.ascontiguousarray(geom["f"], "i")
    np.testing.assert_allclose(cloth[0], geom["start"] * 1000, atol=0.0001)
    np.testing.assert_array_equal(
        np.load(folder / "drive.npz")["acc"], np.load(control / "drive.npz")["acc"]
    )
    w = rig["region_weights"][ids]
    chest = w[:, 1:3].sum(1) > 0.35
    xyz = rig["vertices_cm"][ids] * 10
    waist = (abs(xyz[:, 0]) < 220) & (xyz[:, 2] > 40) & (xyz[:, 2] < 120)
    zone = chest if tee else waist
    # Comparison in moving local coordinates. Front surface faces -Y in the rest pose.
    z = 60 if tee else 120
    local = (cloth - 10 * mat[:, 0, None, :, 3]) @ mat[:, 0, :, :3]
    shift = local[:, :, 2] - local[z, :, 2]
    if tee:
        marks = shirt_marks(ids)
        g = Metric(Path(os.environ["P0"]))
        np.testing.assert_array_equal(tri, g.tri)
        a, b, h = g.form.T
        edge = np.unique(g.rim)
        hem = edge[h[edge] < 20]
        assert len(hem) == 64
        front, back = hem[b[hem] < -9], hem[b[hem] > 0]
        top = (abs(a) < 18) & (h >= 33) & (h < 40)
        angle = track["angle"]
        rest = geom["rest"] * 1000
        paths = [nearest(body[i, marks].astype(float) * 1000, cloth[i], tri, rest) for i in range(n)]
        gap, texture = map(np.asarray, zip(*paths))
    else:
        front, back = [-104 + 78], [-104 + 26]
    rows = []
    # Compare the actual cloth against the corresponding unloaded body, without recooking.
    for j in range(0, n, 12):
        sl = slice(j, j + 12)
        pose = p[index[sl]].astype(float) * 1000
        core = c[index[sl]].astype(float) * 1000
        y = np.ascontiguousarray(body[sl], float) * 1000
        ref = np.ascontiguousarray(unloaded[sl, : len(ids)], float) * 1000
        tool = (cloth[sl], tri)
        actual = check(pose, core, ids, y, tool)
        substitute = check(pose, core, ids, ref, tool)
        for k, hits in enumerate(actual):
            t = j + k
            delta = y[k] - ref[k]
            neck = norm(y[k] - pose[k, ids])
            vol = volume(full[t, :start].astype(float) * 1000, shell)
            v0 = volume(unloaded[t].astype(float) * 1000, shell)
            r = dict(
                frame=t,
                front=np.median(shift[t, front]),
                back=np.median(shift[t, back]),
                region95=np.percentile(norm(delta[zone]), 95),
                region_max=norm(delta[zone]).max(),
                chest_peak=neck[chest].max(),
                delta_volume_pct=100 * (vol / v0 - 1),
                unloaded_pairs=substitute[k, 5],
                unloaded_self=substitute[k, 0],
                **dict(zip(FIELDS, hits)),
            )
            if tee:
                ratio, over, edges = g.limits(cloth[t] / 10)
                r.update(
                    angle=angle[t],
                    hem=np.median(shift[t, hem]),
                    upper_front=np.median(shift[t, top & (b < -9)]),
                    upper_back=np.median(shift[t, top & (b > 0)]),
                    mark_up=np.median(y[k, marks, 2] - body[z, marks, 2] * 1000),
                    unloaded_up=np.median(ref[k, marks, 2] - unloaded[z, marks, 2] * 1000),
                    pull=np.median(delta[marks, 2] - (body[z, marks, 2] - unloaded[z, marks, 2]) * 1000),
                    inward=np.median(delta[marks, 1]),
                    gap=np.median(gap[t]),
                    material_z=np.median(texture[t] - texture[z]),
                    ratio=ratio,
                    over_faces=over,
                    over_edges=edges,
                )
            else:
                belt = local[t, :104]
                axis = mat[t, 0, :, :3]
                q = (ref[k, waist] - 10 * mat[t, 0, :, 3]) @ axis
                v = delta[waist] @ axis
                radial = q[:, :2] - np.array([0, -35])
                push = -np.sum(v[:, :2] * radial, axis=1) / np.maximum(norm(radial), 1.0e-8)
                r.update(
                    drop=110 - belt[:, 2].mean(),
                    tilt=np.ptp(belt[:, 2]),
                    span=norm(belt - np.roll(belt, 1, axis=0)).sum(),
                    inward95=np.percentile(push, 95),
                )
            rows.append(r)
    table(folder / "frames.csv", rows)
    phases = (
        [("settle", 0, 61), ("up", 61, 130), ("hold", 130, 171), ("down", 171, 241), ("rest", 241, n)]
        if tee
        else [("settle", 0, 121), ("squat", 121, 261), ("turn", 261, 367), ("rest", 367, n)]
    )
    stats = []
    for phase, lo, hi in phases + [("all", 0, n)]:

        def arr(key, segment=rows[lo:hi]):
            return np.array([r[key] for r in segment])

        row = {"phase": phase, "frames": hi - lo}
        for key in (
            "contact",
            "cloth_self",
            "unloaded_pairs",
            "core",
            "new_self",
            "unloaded_self",
            "chest_self",
        ):
            a = arr(key)
            row[key + "_frames"] = np.count_nonzero(a)
            row[key + "_sum"] = int(a.sum())
        for key in ["front", "back", "region95", "chest_peak", "delta_volume_pct"] + (
            ["hem", "mark_up", "unloaded_up", "pull", "inward", "gap", "ratio", "material_z"]
            if tee
            else ["drop", "tilt", "span", "inward95"]
        ):
            v = arr(key)
            for suffix, x in [("min", v.min()), ("max", v.max()), ("end", v[-1])]:
                row[key + "_" + suffix] = x
        stats.append(row)
    table(folder / "phases.csv", stats)
    selected = (
        [0, 60, 75, 105, 130, 150, 170, 195, 225, 240, n - 1]
        if tee
        else [0, 120, 138, 177, 230, 260, 347, 366, n - 1]
    )
    table(folder / "sample.csv", [rows[i] for i in selected])
    print(name, stats[-1], flush=True)


if __name__ == "__main__":
    measure(sys.argv[1])
