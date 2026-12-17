"""SF6.6. Independent strain audit relative to the P0 and Vellum rest metrics."""

import csv
import sys
from pathlib import Path

import numpy as np
from model import Model, norm, table
from shell import patch

here = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(here / "../PPFTee"), str(here / "ChestResponse")]
from initial import inverse, sigma
from measure_response import area_vector, surface_change


def save(file, rows):
    table(
        Path(file),
        [
            {k: round(float(v), 6) if isinstance(v, (np.floating, float)) else v for k, v in row.items()}
            for row in rows
        ],
    )


def read(file):
    with Path(file).open() as f:
        return list(csv.DictReader(f))


def openings(g):
    # Four boundary components, in order around each loop.
    adj = {}
    for i, j in g.rim:
        adj.setdefault(i, []).append(j)
        adj.setdefault(j, []).append(i)
    seen = set()
    loops = []
    for start in adj:
        i = start
        loop = []
        while i not in seen:
            seen.add(i)
            loop.append(i)
            i = next((j for j in adj[i] if j not in seen), i)
        if loop:
            loops.append(loop)
    assert len(loops) == 4
    return loops


def wraps(q, frame):
    heads = (motion[frame] @ joints[:, :, None])[:, :, 0]
    joint = dict(zip(m.labels, heads))
    for loop in loops:
        x, _, z = g.form[loop].mean(0)
        if abs(x) > 15:
            side = ".L" if x > 0 else ".R"
            p = joint["upperarm01" + side]
            axis = joint["lowerarm01" + side] - p
            axis /= norm(axis)
        else:
            p = joint["neck01" if z > 40 else "spine04"]
            axis = np.array([0.0, 0.0, 1.0])
        d = q[loop] - p
        d -= (d @ axis)[:, None] * axis
        nxt = np.roll(d, 1, 0)
        if abs(round(np.arctan2(np.cross(d, nxt) @ axis, (d * nxt).sum(1)).sum() / (2 * np.pi))) != 1:
            return 0
    return 1


def strain(q, frame):
    au = sigma(q, g, g.inv)
    ar = sigma(q, g, key)
    over = (au > 1.02) | (ar > 1.02)
    return {
        "wrapped": wraps(q, frame),
        "over": int(over.sum()),
        "uv_max_pct": (au.max() - 1) * 100,
        "rest_max_pct": (ar.max() - 1) * 100,
        "p95_pct": (np.percentile(au, 95) - 1) * 100,
        "edge_pct": (np.max(norm(q[g.edges[:, 0]] - q[g.edges[:, 1]]) / length) - 1) * 100,
    }


def shape(q, seed, body, reference):
    area = area_vector(q[g.tri])
    prev = area_vector(seed[g.tri])
    delta = body[ids] - reference[ids]
    n = area_vector(reference[ids][f])
    unit = np.zeros_like(delta)
    np.add.at(unit, f.ravel(), np.repeat(n, 3, axis=0))
    unit /= norm(unit)[:, None].clip(1e-10)
    inward = -(unit * delta).sum(1) * 10
    return dict(
        turned=int(((area * prev).sum(1) <= 0).sum()),
        min_area_ratio=np.min(norm(area) / area_rest),
        max_mm=norm(delta).max() * 10,
        apex_mm=np.median(inward[apex]),
        inward_mm=inward.max(),
        outward_mm=-inward.min(),
        **surface_change(reference[ids][f], body[ids][f]),
    )


p0, p1, src = map(Path, sys.argv[1:4])
m = Model(p0, p1, "S")
g = m.g
loops = openings(g)
joints = np.column_stack([m.heads, np.ones(len(m.heads))])
motion = np.load(p0 / "S/arms_up.npz")["transform_cm"]
data = np.load(src / "input/S/input.npz")
ids, f, free, _ = patch(data)
points = data["body"][0, ids]
apex = np.concatenate(
    [
        np.where((points[:, 0] * s > 0) & free)[0][
            np.argsort(points[(points[:, 0] * s > 0) & free, 1])[:5]
        ]
        for s in [-1, 1]
    ]
)
rest = data["rest"] * 100
key = inverse(rest, g.tri)
area_rest = norm(area_vector(rest[g.tri]))
length = norm(rest[g.edges[:, 0]] - rest[g.edges[:, 1]])
control = np.load(src / "S_grip/trajectory.npz")["shirt"].astype(float) * 100
static = []
for name, i in [
    ("rigid", 0),
    ("standing", 0),
    ("middle", 42),
    ("raised", 90),
    ("clean", 0),
    ("bend", 42),
    ("top", 90),
    ("fixed", 0),
    ("smooth", 0),
    ("mid_smooth", 42),
    ("high_smooth", 90),
]:
    d = Path(name)
    fit = np.load(d / "fit_9.npz")
    inp = read(d / "fit.csv")[-1]
    seed = data["start"] * 100 if not i else control[i + 30]
    shirt = fit["shirt"]
    static.append(
        dict(
            case=name,
            phase=i,
            **strain(shirt, i),
            **shape(shirt, seed, fit["skin"], data["body"][i] * 100),
            **{k: inp[k] for k in ("hits", "folds", "added", "through_original", "depth_excess_mm")},
        )
    )
save("static.csv", static)
details = []
summary = []
for name in sys.argv[4:]:
    folder = src if name == "original" else Path(name)
    suffix = "_torso" if name in ("compressed", "torso") else ""
    d = folder / ("S_grip" + suffix)
    stats = read(d / "frames.csv")
    r = np.load(d / "trajectory.npz")
    ref = np.load(folder / ("S_bare" + suffix) / "trajectory.npz")
    shirts = r["shirt"].astype(float) * 100
    rows = []
    for i, q in enumerate(shirts):
        j = max(0, i - 30)
        row = dict(case=name, frame=i, **strain(q, j))
        rows.append(row)
        if i not in [0, 1, 5, 30, 72, 120, 210]:
            continue
        base = data["body"][j].copy() * 100
        base[r["ids"]] = ref["skin"][42 + i].astype(float) * 100
        body = base.copy()
        body[r["ids"]] = r["skin"][i].astype(float) * 100
        # Use the prior drape as a common posed reference for the fabric normals.
        details.append(
            dict(
                **row,
                **shape(q, control[i], body, base),
                **{
                    k: stats[i][k]
                    for k in (
                        "angle",
                        "hem_front_mm",
                        "hem_back_mm",
                        "mark_motion_mm",
                        "volume_pct",
                        "hits",
                        "folds",
                    )
                },
            )
        )
    save(folder / "two_percent.csv" if name != "original" else "original_strain.csv", rows)
    summary.append(
        dict(
            case=name,
            frames=len(rows),
            within=sum(r["over"] == 0 for r in rows),
            lost=sum(not r["wrapped"] for r in rows),
            max_uv_pct=max(r["uv_max_pct"] for r in rows),
            max_rest_pct=max(r["rest_max_pct"] for r in rows),
            **{k: sum(int(t[k]) > 0 for t in stats) for k in ["hits", "folds", "skin_pairs", "rotated"]},
            peak_skin_turns=max(int(t["rotated"]) for t in stats),
        )
    )
save("poses.csv", details)
save("checks.csv", summary)
