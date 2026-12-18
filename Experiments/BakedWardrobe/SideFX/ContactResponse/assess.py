"""Read the physical trajectory and assess both visible skin and the internal partitions."""

import ctypes as ct
import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "DenseCompression"))
from analyze import sections
from audit_press import audit, read, table
from diagnose import ptr, rig
from measure import volume

# isort: split
from skirt import AROUND, OPENING, ROWS


def check_lids(v, outer, cap):
    f = np.ascontiguousarray(np.vstack([outer, cap]), "i")
    values = np.empty(len(v), "i")
    fn = ct.CDLL("./lids.so").check_lids
    fn.restype = None
    fn(len(v), v.shape[1], len(f), len(outer), ptr(f), ptr(v), ptr(values))
    return values


def chambers(folder):
    with np.load(folder / "trajectory.npz") as d:
        raw = d["x"].astype(float) * 1000
    with np.load("strip_fast/trajectory.npz") as old:
        outer = old["faces"]
    data = np.load("split/partition.npz")
    regions = np.split(data["faces"], data["ends"][:2])
    base = int(data["base"])
    rest = data["rest"][:, [0, 2, 1]] * [1000, -1000, 1000]
    part = np.repeat(rest[None], len(raw), 0)
    part[:, :base] = raw[:, :base]
    part = np.ascontiguousarray(part[:, data["source"]])
    actual = folder.name.startswith("split")
    if actual:
        # Measure the real chamber geometry including distinct, coincident seam vertices.
        np.testing.assert_allclose(raw[:, : len(rest)], part, atol=0.001)
    lid = regions[0][(regions[0] >= base).any(1)]
    errors = check_lids(part, outer, lid)
    rows = []
    for i, v in enumerate(part):
        amounts = [volume(v, f) for f in regions]
        reference = volume(v, outer)
        np.testing.assert_allclose(sum(amounts), reference, atol=0.001)
        rows.append(
            {
                "frame": i,
                "total_ml": reference,
                "body_ml": amounts[0],
                "left_ml": amounts[1],
                "right_ml": amounts[2],
                "lid_pairs": errors[i],
            }
        )
    table(folder / "volumes.csv", rows)
    print(folder, "partition", rows[30], rows[102], rows[168], errors.max(), flush=True)
    result = sections(folder, "front" if "front" in folder.name else "strip", released=True)
    for key in ("body_ml", "left_ml", "right_ml", "total_ml"):
        result["load_" + key] = rows[102][key] - rows[-1][key]
        result["settle_" + key] = rows[30][key] - rows[0][key]
    result["lid_peak"] = errors.max()
    table(folder / "result.csv", [result])


def excitation(folder):
    actual = np.load(folder / "observed.npy")
    with np.load(folder / "input.npz") as d:
        common = d["common"][:, None]
        gain = d["gain"]
        n = int(d["n"])
        target = common + np.clip(np.clip(common * gain[:, 0], -30, 30) * gain[:, 1], -30, 30)
    assert target.shape == actual.shape and np.isfinite(actual).all()
    # DOP samples the load at a substep. Compare the extrema, time and particle sets.
    traces = []
    for t, v in enumerate(actual):
        traces.append(
            {
                "frame": t,
                "body_min": v[:n].min(),
                "body_max": v[:n].max(),
                "garment_min": v[n:].min(),
                "garment_max": v[n:].max(),
                "input_mm_s2": common[t, 0] * 1000,
            }
        )
    table(folder / "force.csv", traces)
    print(
        folder,
        "input, sampled, difference",
        target.min(),
        target.max(),
        actual.min(),
        actual.max(),
        abs(actual - target).max(),
        flush=True,
    )
    np.testing.assert_allclose(actual, target, atol=1.0e-5)
    assert abs(actual).max() > 1.0
    return actual


def skirt_rows(folder):
    _p, _ids, _y, z, _f = read(folder)
    with np.load(folder / "garment.npz") as d:
        assert not d["grip"].any()
        rest = d["rest"] * 1000
    top = z[:, :AROUND]
    hem = z[:, -AROUND:]
    assert z.shape[1] == ROWS * AROUND
    edge = np.linalg.norm(np.roll(top, 1, axis=1) - top, axis=2)
    ref = np.linalg.norm(np.roll(rest[:AROUND], 1, axis=0) - rest[:AROUND], axis=1)
    np.testing.assert_allclose(ref.sum(), OPENING[folder.name])
    rows = []
    for i, ring in enumerate(top):
        h = ring[:, 2]
        rows.append(
            {
                "frame": i,
                "drop_mm": 110 - h.mean(),
                "low_mm": h.min(),
                "high_mm": h.max(),
                "front_mm": h[78],
                "back_mm": h[26],
                "tilt_mm": np.ptp(h),
                "opening_mm": edge[i].sum(),
                "strain95_pct": np.percentile((edge[i] / ref - 1) * 100, 95),
                "hem_mm": hem[i, :, 2].mean(),
            }
        )
    table(folder / "skirt.csv", rows)
    print(
        folder,
        "upper drop at 30,86,122,138,168",
        *[round(rows[t]["drop_mm"], 2) for t in [30, 86, 122, 138, 168]],
        flush=True,
    )


def pulse(folder):
    _p, ids, y, z, _f = read(folder)
    _, _, ref, _, _ = read(Path("strip_fast"))
    w = rig["region_weights"][ids]
    chest = (w[:, 1:3].sum(1) > 0.35) & (rig["mobility"][ids] > 0)
    rows = []
    for t, delta in enumerate(y - ref):
        dist = np.linalg.norm(delta[chest], axis=1)
        rows.append(
            {
                "frame": t,
                "chest_mm": dist.max(),
                "p95_mm": np.percentile(dist, 95),
                "z_mm": delta[chest, 2].mean(),
                "cloth_mm": z[t, :, 2].mean(),
            }
        )
    table(folder / "pulse.csv", rows)
    print(folder, "chest deviation from static grip", max(row["chest_mm"] for row in rows), flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        folder = Path(name)
        if name not in ("strip_fast", "front_fast"):
            audit(folder)
        if name in OPENING:
            excitation(folder)
            skirt_rows(folder)
        elif name in ("pulse", "weighted"):
            excitation(folder)
            pulse(folder)
        else:
            chambers(folder)
