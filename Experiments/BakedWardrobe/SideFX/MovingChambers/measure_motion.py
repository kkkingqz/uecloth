"""Per-frame surface, interface and skirt checks. Distances in mm, volumes in ml."""

import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
from chambers import expand

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "ContactResponse"))
from assess import check_lids
from audit_press import FIELDS
from diagnose import check, rig, volume

# isort: split
sys.path.insert(0, str(here.parent / "RepeatedMotion"))
from evaluate import contacts

PHASES = {
    "stand": (0, 121),
    "walk": (121, 241),
    "squat": (241, 325),
    "arms": (325, 457),
    "turn": (457, 487),
    "stop": (487, 557),
    "all": (0, 557),
}


def save(file, rows):
    with open(file, "w") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(
                {
                    k: round(float(v), 5) if isinstance(v, (float, np.floating)) else v
                    for k, v in row.items()
                }
            )


def seam_edges(lid, outer):
    edges = np.sort(lid, axis=1)[:, :2]
    lookup = {(a, b): i for i, f in enumerate(outer) for a, b in zip(f, np.roll(f, -1))}
    return outer[np.array([[lookup[u, v], lookup[v, u]] for u, v in edges])]


def seam_angle(raw, edges):
    v = raw[edges]
    a = np.cross(v[:, :, 1] - v[:, :, 0], v[:, :, 2] - v[:, :, 0])
    a /= np.linalg.norm(a, axis=-1, keepdims=True)
    return np.degrees(np.arccos(np.clip((a[:, 0] * a[:, 1]).sum(1), -1, 1))).max()


def garment_stats(z, m, rest):
    ring = z[:104]
    hem = z[-104:]
    length = np.linalg.norm(ring - np.roll(ring, 1, axis=0), axis=1)
    reference = np.linalg.norm(rest[:104] - np.roll(rest[:104], 1, axis=0), axis=1)
    # Undo the root's world transform including the 180 degree turn.
    local = (ring - 10 * m[:, 3]) @ m[:, :3]
    down = 110 - local[:, 2]
    return {
        "drop": down.mean(),
        "front": down[78],
        "back": down[26],
        "tilt": np.ptp(down),
        "span": length.sum(),
        "elongation95": np.percentile((length / reference - 1) * 100, 95),
        "high": local[:, 2].max(),
        "hem_z": hem[:, 2].mean() - 10 * m[2, 3],
    }


def measure(name):
    folder = Path(name)
    dressed = name != "body"
    multi = name != "common"
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    meta = json.loads((folder / "audit.json").read_text())
    assert meta["counts"]["pressure"] == (3 if multi else 1)
    print(name, meta["warnings"], flush=True)
    with np.load("targets.npz") as data:
        p, c, index, m = [data[k] for k in ("p", "c", "index", "m")]
    part = dict(np.load(folder / "partition.npz"))
    n = int(part["base"])
    with np.load(Path(os.environ["CONTACT"]) / "strip_fast" / "trajectory.npz") as orig:
        outer = orig["faces"]
    with np.load(folder / "trajectory.npz") as sim:
        ids = sim["ids"].astype("i")
        raw = sim["x"]
    assert len(raw) == len(m) == 557 and np.isfinite(raw).all()
    np.testing.assert_array_equal(
        ids, np.load(Path(os.environ["CONTACT"]) / "inertia" / "trajectory.npz")["ids"]
    )
    f = np.split(part["faces"], part["ends"][:2])
    lid = f[0][(f[0] >= n).any(1)]
    edges = seam_edges(lid, outer)
    solid = len(part["rest"]) if multi else n
    if dressed:
        with np.load(folder / "garment.npz") as cloth:
            assert int(cloth["n"]) == solid and not cloth["grip"].any()
            rest = cloth["rest"] * 1000
            tri = np.ascontiguousarray(cloth["f"], "i")
        assert raw.shape[1] == solid + 2704
    # Build the expected anchored copies independently from the skinned rim.
    base = np.broadcast_to(part["rest"][:n], (len(p) + 1, n, 3)).copy()
    base[1:, : len(ids)] = p[:, ids][:, :, [0, 2, 1]] * [1, 1, -1]
    expected = expand(base, part)[1:]
    target_vol = np.array(
        [[volume(v, region) for region in f[1:]] for v in expected.astype(float) * 1000]
    )
    expected = expected[:, n:].copy()
    del base
    chest = rig["region_weights"][ids, 1:3].sum(1) > 0.35
    rows = []
    for t in range(0, len(m), 20):
        sl = slice(t, t + 20)
        ref = p[index[sl]].astype(float) * 1000
        core = c[index[sl]].astype(float) * 1000
        xyz = raw[sl].astype(float) * 1000
        y = np.ascontiguousarray(xyz[:, : len(ids)])
        tool = (np.ascontiguousarray(xyz[:, solid:]), tri) if dressed else None
        hit = check(ref, core, ids, y, tool)
        delta = y - ref[:, ids]
        display = ref.copy()
        display[:, ids] = y
        details = contacts(ref, core, display)
        np.testing.assert_array_equal(details[:, 6:9].sum(1), hit[:, 0])
        test = expected[index[sl]][:, :, [0, 2, 1]] * [1000, -1000, 1000]
        if multi:
            skin = np.ascontiguousarray(xyz[:, :solid])
            # At the seam the two copies must never drift apart.
            np.testing.assert_allclose(skin[:, n:], skin[:, part["source"][n:]], atol=1e-3)
            np.testing.assert_allclose(skin[:, n:], test, atol=0.002)
        else:
            # Virtual partition on the same visible vertices, only for volume accounting.
            skin = np.concatenate([xyz[:, :n], test], axis=1)
            skin = np.ascontiguousarray(skin[:, part["source"]])
        collisions = check_lids(skin, outer, lid)
        for i, point in enumerate(xyz):
            frame = t + i
            lengths = np.linalg.norm(delta[i, chest], axis=1)
            record = dict(
                frame=frame,
                chest_peak=lengths.max(),
                chest95=np.percentile(lengths, 95),
                chest_vertical=delta[i, chest, 2].mean(),
                seam_angle=seam_angle(point, edges),
                arm_pairs=details[i, 8],
                knee_pairs=details[i, 7],
                **dict(zip(FIELDS, hit[i])),
            )
            v = [volume(skin[i], j) for j in f]
            np.testing.assert_allclose(sum(v), volume(point, outer), atol=0.001)
            base_ml = part["vol"][1:] * 1e6
            record.update(
                lid_hits=collisions[i],
                body_ml=v[0],
                left_ml=v[1],
                right_ml=v[2],
                error_pct=max(abs(np.array(v[1:]) / base_ml - 1)) * 100,
                target_error_pct=max(abs(target_vol[index[frame]] / base_ml - 1)) * 100,
            )
            if dressed:
                record.update(garment_stats(point[solid:], m[frame, 0], rest))
            rows.append(record)
        print(name, t, flush=True)
    save(folder / "measurements.csv", rows)
    summaries = []
    for phase, (lo, hi) in PHASES.items():
        entries = rows[lo:hi]

        def data(key, entries=entries):
            return np.array([r[key] for r in entries])

        out = {
            "run": name,
            "phase": phase,
            "frames": len(entries),
            "chest_mm": max(data("chest_peak")),
            "chest95_mm": max(data("chest95")),
            "seam_deg": max(data("seam_angle")),
        }
        for metric in (
            "new_self",
            "arm_pairs",
            "knee_pairs",
            "chest_self",
            "core",
            "chest_core",
            "lid_hits",
            "contact",
            "cloth_self",
        ):
            values = (
                data(metric)
                if metric in entries[0] and (dressed or metric not in ("contact", "cloth_self"))
                else None
            )
            out[metric + "_frames"] = np.count_nonzero(values) if values is not None else ""
            out[metric + "_peak"] = int(max(values)) if values is not None else ""
        for key in ("error_pct", "target_error_pct", "drop", "tilt", "span", "elongation95"):
            out[key + "_max"] = max(data(key)) if key in entries[0] else ""
        for key in ("drop", "front", "back", "tilt", "left_ml", "right_ml", "span"):
            out[key + "_end"] = entries[-1].get(key, "")
        summaries.append(out)
    save(folder / "phases.csv", summaries)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        measure(name)
