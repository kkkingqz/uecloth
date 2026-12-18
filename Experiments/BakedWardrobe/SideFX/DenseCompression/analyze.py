"""Fixed-space sections, volume accounting and contact diagnostics. Lengths in mm."""

import ctypes as ct
import os
import sys
from pathlib import Path

import numpy as np
from audit_press import read, rig, table
from diagnose import ptr
from measure import normal, swept_ml, volume
from textile import BELTS, END, FIT, HOLD, OFF, SETTLE

pitch = np.arange(-120, 121, 2)
U, V = np.meshgrid(pitch, pitch)
project = ct.CDLL("./project.so").project
project.restype = None


def surface(v, f, x0, z0):
    p = np.stack([v[:, 0] - x0, v[:, 2] - z0, -v[:, 1]], 1)
    a = np.ascontiguousarray(p[f], float)
    out = np.full(U.shape, -np.inf)
    project(len(a), ptr(a), ptr(out))
    return out


def sections(folder, case=None, *, released=False):
    case = case or folder.name.split("_")[0]
    released = released or case in ("cap", "single")
    belt = case in BELTS
    side = case == "front"
    x0, z0 = (0, 80) if belt else (90, 250)
    base, end = (0, END) if belt else (SETTLE, HOLD)
    p, ids, y, z, f = read(folder)
    faces = rig["faces"]
    mobile = faces[(rig["mobility"][faces] > 0).any(1)]
    with np.load(Path(os.environ["MATERIAL"]) / "main/trajectory.npz") as settled:
        np.testing.assert_array_equal(ids, settled["ids"])
        free = settled["x"][120, : len(ids)].astype(float) * 1000
    global_rest = free
    if released:
        # Compare the local chamber against its own unloaded stance after recovery.
        free = y[END]
    p[ids] = free
    ref = surface(p, faces, x0, z0)
    before = p[mobile]
    n = normal(before)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    x, depth, h = before.mean(1).T
    nominal = np.abs(h - z0) <= 30
    if belt:
        local = abs(h - z0) <= 60
        under = nominal
    elif side:
        local = (x > 0) & (x < 180) & (abs(h - z0) <= 90) & (depth < -85)
        under = local & (abs(x - x0) <= 30)
    else:
        width = 120 if case == "broad" else 30
        local = (abs(x) < 180) & (abs(h - z0) <= width + 60) & (depth < -85)
        under = local & (abs(h - z0) <= width)
    with np.load(folder / "garment.npz") as garment:
        rest = garment["rest"] * 1000
    e = np.unique(np.sort(np.stack([f, np.roll(f, -1, 1)], 2).reshape(-1, 2), 1), axis=0)

    def lengths(v):
        return np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)

    def circumference(v):
        ring = v.reshape(7, -1, 3)[3]
        return np.linalg.norm(ring - np.roll(ring, 1, 0), axis=1).sum()

    if belt:
        np.testing.assert_allclose(circumference(rest), BELTS[case], atol=1e-6)
        ring = z.reshape(len(z), 7, -1, 3)[:, 3, :, 2]
        table(
            folder / "belt.csv",
            [
                {
                    "frame": t,
                    "front_mm": q[78] - 80,
                    "back_mm": q[26] - 80,
                    "span_mm": np.ptp(q),
                    "length_mm": circumference(z[t]),
                }
                for t, q in enumerate(ring)
            ],
        )

    pairs = np.genfromtxt(folder / "pairs.csv", delimiter=",", names=True)
    assert len(pairs) == len(y)
    middle = (np.abs(U) <= 14) & (np.abs(V) <= 12)
    zone = (np.abs(U) <= 36) & (np.abs(V) <= 50)
    v0 = volume(p, faces)
    rows = []
    profiles = []
    for k in sorted({base, FIT, HOLD, OFF, END, 30, 60, 96, 162}):
        p[ids] = y[k]
        skin = surface(p, faces, x0, z0)
        fabric = surface(z[k], f, x0, z0)
        delta = np.subtract(
            ref, skin, out=np.zeros_like(ref), where=np.isfinite(ref) & np.isfinite(skin)
        )
        assert np.isfinite(skin[zone]).all() and np.isfinite(ref[zone]).all()
        usable = np.isfinite(fabric) & np.isfinite(skin)
        gap = np.subtract(fabric, skin, out=np.full_like(skin, np.inf), where=usable)
        # A projected fold can hide a patch. Follow the same triangles in 3D.
        after = p[mobile]
        nx, ny, nz = after.mean(1).T
        along3, cross3 = (nz - z0, nx - x0) if side else (nx - x0, nz - z0)
        mid = (np.abs(along3) <= 20) & (ny < -85)
        outward = np.einsum("ij,ij->i", n, (after - before).mean(1))

        def ridge(distance, mid=mid, outward=outward):
            mask = mid & (distance > 0) & (distance <= 30)
            return np.percentile(outward[mask], 95) if mask.any() else ""

        # Use the centre section for both hems, including the wide panel's far edges.
        line = z[k]
        a, b = (line[:, 2] - z0, line[:, 0] - x0) if side else (line[:, 0] - x0, line[:, 2] - z0)
        edges = b[(np.abs(a) <= 20) & (line[:, 1] < -85)]
        if len(edges):
            lo, hi = edges.min(), edges.max()
        else:
            lo, hi = np.nan, np.nan
        sweep = swept_ml(before, p[mobile])
        err = volume(p, faces) - v0
        np.testing.assert_allclose(sweep.sum(), err, atol=0.001)
        pos = np.maximum(sweep, 0)
        move = np.linalg.norm(y[k] - free, axis=1)
        strain = 100 * (lengths(z[k]) / lengths(rest) - 1)
        at_cloth = (np.abs(U) <= 14) & (np.abs(V - (hi + lo) / 2) <= 12) if belt else middle
        rows.append(
            {
                "frame": k,
                "length_mm": circumference(z[k]) if belt else "",
                "cloth_center_mm": np.median(delta[at_cloth]) if at_cloth.any() else "",
                "strain95_pct": np.percentile(strain, 95),
                "strain_max_pct": strain.max(),
                "center_mm": np.median(delta[middle]),
                "peak95_mm": np.percentile(delta[zone], 95),
                "moved_max_mm": move.max(),
                "edge_low_mm": lo,
                "edge_high_mm": hi,
                "bulge_low95_mm": ridge(lo - cross3),
                "bulge_high95_mm": ridge(cross3 - hi),
                "projected_near_cm2": np.sum(zone & (gap >= 0) & (gap <= 2.5)) * 0.04,
                "cloth_z_mm": z[k, :, 2].mean(),
                "volume_ml": v0 + err,
                "change_ml": err,
                "in_ml": pos.sum() - err,
                "out_ml": pos.sum(),
                "under_out_ml": pos[under].sum(),
                "adjacent_out_ml": pos[local & ~under].sum(),
                "remote_out_ml": pos[~local].sum(),
                "rigid_pairs": pairs["rigid_contact"][k],
                "near_points": pairs["cloth_near"][k],
            }
        )
        for axis, idx in [("x", (60, slice(None))), ("z", (slice(None), 60))]:
            for at, b, a, c in zip(pitch, ref[idx], skin[idx], fabric[idx]):
                if np.isfinite(b) and np.isfinite(a):
                    profiles.append(
                        {
                            "frame": k,
                            "axis": axis,
                            "offset_mm": at,
                            "free_mm": b,
                            "skin_mm": a,
                            "cloth_mm": c if np.isfinite(c) else "",
                        }
                    )
    table(folder / "profiles.csv", profiles)
    table(folder / "shape.csv", rows)
    loaded = next(row for row in rows if row["frame"] == end)
    print(folder, {k: round(float(v), 2) if v != "" else "-" for k, v in loaded.items()}, flush=True)
    return dict(
        run=folder.name,
        reference="released" if released else "main120",
        **loaded,
        hold_delta_mm=""
        if belt
        else loaded["center_mm"] - next(r["center_mm"] for r in rows if r["frame"] == FIT),
        from_start_mm=loaded["center_mm"] - rows[0]["center_mm"],
        last_cloth_z_mm=rows[-1]["cloth_z_mm"] - rows[-2]["cloth_z_mm"],
        release_max_mm="" if belt or released else rows[-1]["moved_max_mm"],
        free_vs_global_mm=np.linalg.norm(free - global_rest, axis=1).max(),
        last_6_frames_mm=np.linalg.norm(y[END] - y[END - 6], axis=1).max(),
        skin_cloth_peak=pairs["contact"].max(),
        skin_new_self_peak=pairs["new_self"].max(),
        core_peak=pairs["core"].max(),
        cloth_self_peak=pairs["cloth_self"].max(),
    )


def chamber_control(runs):
    # Apply the same virtual enclosure to all runs, including the fixed fan.
    with np.load("local_fast/chamber.npz") as local:
        tri = local["f"]
        anchor = local["anchor"][[0, 2, 1]] * [1000, -1000, 1000]
    end = tri.max()
    rows = []
    for run in runs:
        with np.load(run + "/trajectory.npz") as data:
            raw = data["x"].astype(float) * 1000
            shell = data["faces"]
            assert shell.max() == end - 1
            ids = data["ids"]
        external = rig["vertices_cm"].astype(float) * 10
        external[ids] = raw[0, : len(ids)]
        difference = volume(external, rig["faces"]) - volume(raw[0], shell)
        if run != "strip_fast":
            assert np.linalg.norm(raw[:, end] - anchor, axis=1).max() < 0.001
        pairs = np.genfromtxt(run + "/pairs.csv", delimiter=",", names=True)
        for frame, x in enumerate(raw):
            v = np.vstack([x[:end], anchor])
            body_ml = volume(x, shell) + difference
            if frame in (SETTLE, HOLD, END):
                external[ids] = x[: len(ids)]
                np.testing.assert_allclose(volume(external, rig["faces"]), body_ml, atol=0.001)
            rows.append(
                {
                    "run": run,
                    "frame": frame,
                    "chamber_ml": volume(v, tri),
                    "body_ml": body_ml,
                    "max_mm": np.linalg.norm(x[:end] - raw[0, :end], axis=1).max(),
                    "skin_self_extra": pairs[frame]["new_self"],
                    "core": pairs[frame]["core"],
                    "skin_cloth": pairs[frame]["contact"],
                }
            )
    table("chamber.csv", rows)


if __name__ == "__main__":
    if "local_fast" in sys.argv and "strip_fast" in sys.argv:
        chamber_control(
            [
                s
                for s in sys.argv
                if s in ("strip_fast", "local_fast", "capcheck_fast", "cap_fast", "single_fast")
            ]
        )
    table(
        "overview.csv",
        [sections(Path(name)) for name in sys.argv[1:] if name not in ("local_fast", "capcheck_fast")],
    )
