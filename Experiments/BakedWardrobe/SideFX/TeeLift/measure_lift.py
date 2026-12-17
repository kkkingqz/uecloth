"""SF6.4. Reconstruct the body used by the solver, compare to a matched unloaded motion."""

import ctypes as ct
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from model import Model, norm
from shape import Probe

here = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(here / p) for p in ("HemisphereSlip", "ChestResponse", "../PPFTee")]
from analyze import Checker
from measure_response import surface_change
from metrics import centroid, check_shell, initialize, nearest, save


def landmarks(ids, free, p):
    # Same material points on both bodies, selected once on S.
    q = p[ids]
    return np.concatenate(
        [
            np.where((q[:, 0] * s > 0) & free)[0][np.argsort(q[(q[:, 0] * s > 0) & free, 1])[:5]]
            for s in (-1, 1)
        ]
    )


def shape_stats(p, cap, f):
    shell = np.vstack([p, cap])
    v, c = centroid(shell[f])
    assert v > 0
    return v, c[2] * 10


def measure(p0, p1, p3, case):
    k, mode = case.split("_", 1)
    d = Path(case)
    bare = mode.startswith("bare")
    hard = mode.startswith("hard")
    ref = Path(k + ("_bare_six" if "six" in mode else "_bare"))
    torso = mode.endswith("_torso")
    if torso:
        ref = Path(k + "_bare_torso")
    data = dict(np.load(p3 / k / "input.npz"))
    m = Model(p0, p1, k)
    g = m.g
    np.testing.assert_array_equal(data["faces"], m.tri)
    np.testing.assert_array_equal(data["tri"], g.tri)
    np.testing.assert_array_equal(data["rest"], np.load(p1 / "soft/shared_rest_m.npy"))
    motion = dict(np.load(p0 / k / "arms_up.npz"))
    audit = json.loads((d / "audit.json").read_text())
    assert (
        audit["inputs"] == case
        and (audit["pin"] is not None) == torso
        and audit["count"].get("pressure", 0) == int(not hard)
    )
    assert json.loads((d / "exit.json").read_text())["exit"] == 0
    telemetry = json.loads((d / "telemetry.json").read_text())
    if telemetry["gpu_pid"] is not None:
        assert any(a["sample"] and a["sample"][1] for a in telemetry["data"])
    sol = audit["tee"]["solver"]
    assert sol["substeps"] == (6 if "six" in mode else 3)
    assert sol["friction"] == sol["selffriction"] == int(mode != "slick")
    assert sol["static_threshold"] == 2 and sol["dynamic_scale"] == 0.9
    assert audit["tee"]["constraints"] == 9093 and audit["tee"]["rest_max_mm"] < 0.0001
    r = dict(np.load(d / "trajectory.npz"))
    ids, free = r["ids"], r["free"]
    if torso:
        assert len(ids) == 2158 and free.sum() == 2020 and sol["niter"] == 120
        assert audit["count"]["pin"] == free.sum()
    else:
        assert len(ids) == 377 and free.sum() == 305
    face_idx = np.isin(m.tri, ids[free]).any(1)
    unloaded = np.load(ref / "trajectory.npz")["skin"][42:].astype(float) * 100
    shell = np.load(ref / "shell.npz")
    cap = shell["nominal"][:, len(ids) :, :][:, :, [0, 2, 1]].astype(float) * [100, -100, 100]
    triangles = shell["faces"]
    check_shell(triangles)
    rest = np.load(p3 / "S/input.npz")["body"][0]
    mark = landmarks(ids, free, rest)
    offset = 42 if bare else 0
    skin = r["skin"][offset:].astype(float) * 100
    tee = r["shirt"][offset:].astype(float) * 100
    assert np.isfinite(tee).all() and skin.shape == unloaded.shape == (211, len(ids), 3)
    assert np.isfinite(skin).all() and tee.shape == (211, 0 if bare else len(g.form), 3)
    if hard:
        np.testing.assert_allclose(
            skin, data["body"][np.maximum(np.arange(211) - 30, 0)][:, ids] * 100, atol=0.001, rtol=0
        )
    else:
        if torso and not bare and "preload_m" in data:
            np.testing.assert_array_equal(
                data["preload_m"][ids].astype("f").astype(float) * 100, skin[0]
            )
        else:
            np.testing.assert_array_equal(unloaded[0], skin[0])
        np.testing.assert_array_equal(np.load(d / "shell.npz")["faces"], triangles)
    if not bare:
        np.testing.assert_array_equal(data["start"].astype("f").astype(float) * 100, tee[0])
    lib = initialize()
    lib.added.argtypes = [ct.c_int] + [ct.c_void_p] * 4
    changed = np.zeros(len(m.rest), "f")
    changed[ids[free]] = 1
    checker = Checker(Path.cwd(), g, m.tri)
    probe = Probe(Path.cwd(), SimpleNamespace(g=g, shirt=g.form, tri=m.tri))
    a, b, z = m.g.form.T
    local = (abs(a) < 18) & (z >= 33) & (z < 40)
    front = local & (b < -9)
    back = local & (b > 0)
    rows = []
    material = []
    for i, s in enumerate(skin):
        j = max(0, i - 30)
        nominal = np.ascontiguousarray(data["body"][j].astype("f").astype(float) * 100)
        body = nominal.copy()
        np.testing.assert_allclose(s[~free], nominal[ids[~free]], rtol=0, atol=0.001)
        body[ids] = s
        patch = m.tri[face_idx]
        shifts = surface_change(nominal[patch], body[patch])
        extra = lib.added(
            len(m.tri), m.tri.ctypes.data, nominal.ctypes.data, body.ctypes.data, changed.ctypes.data
        )
        tip = cap[42 + j]
        v0, c0 = shape_stats(unloaded[i], tip, triangles)
        v, c = shape_stats(s, tip, triangles)
        delta = (s[mark] - unloaded[i, mark]) * 10
        row = dict(
            case=case,
            frame=i,
            phase=j,
            angle=motion["envelope"][j] * 113,
            skin_pairs=extra,
            **shifts,
            volume_ml=v,
            volume_pct=100 * (v / v0 - 1),
            center_mm=c - c0,
            mark_z_mm=np.median(delta[:, 2]),
            inward_mm=np.median(delta[:, 1]),
            left_z_mm=np.median(delta[:5, 2]),
            right_z_mm=np.median(delta[5:, 2]),
            free_z_mm=np.mean(s[free, 2] - nominal[ids[free], 2]) * 10,
            mark_motion_mm=np.median(s[mark, 2] - skin[30, mark, 2]) * 10,
        )
        if not bare:
            x = tee[i]
            assert x.flags.c_contiguous
            hits, folds, original = checker.check(x, body, nominal)
            flags = np.zeros(len(m.tri), "i")
            depth = 0.0
            if hits:
                assert hits == lib.locate(
                    len(m.tri),
                    m.tri.ctypes.data,
                    body.ctypes.data,
                    len(g.tri),
                    g.tri.ctypes.data,
                    x.ctypes.data,
                    flags.ctypes.data,
                )
                depth = probe.test(body, x)[0, 2]
            cuff, side, hem = m.shifts(motion["transform_cm"][j], data["body"][j] * 100, x[: len(a)])
            ratio, over, edges = g.limits(x)
            # Exact closest triangle within a conservative search box around the 10 marks.
            tri = x[g.tri]
            points = s[mark]
            radius = norm(points[:, None] - x).min(1).max() + 1e-7
            keep = ((tri.max(1) >= points.min(0) - radius) & (tri.min(1) <= points.max(0) + radius)).all(
                1
            )
            gap, zrest = nearest(points, tri[keep], data["rest"][g.tri[keep], 2])
            material.append(zrest * 1000)
            shift = (x - tee[30])[:, 2] * 10
            row.update(
                hits=hits,
                folds=folds,
                original_hits=original,
                chest_pairs=flags[face_idx].sum(),
                depth_mm=depth,
                cuff_mm=cuff,
                side_mm=side,
                hem_mm=hem,
                hem_front_mm=np.median(shift[m.hem[b[m.hem] < -9]]),
                hem_back_mm=np.median(shift[m.hem[b[m.hem] > 0]]),
                front_mm=np.median(shift[: len(a)][front]),
                back_mm=np.median(shift[: len(a)][back]),
                gap_mm=np.median(gap) * 10,
                max_gap_mm=gap.max() * 10,
                ratio=ratio,
                over_faces=over,
                over_edges=edges,
                drift95_mm=np.percentile(norm(x - tee[30]), 95) * 10,
            )
        rows.append(row)
    checker.close()
    if not bare:
        for i, row in enumerate(rows):
            row["rise_mm"] = row["hem_mm"] - rows[30]["hem_mm"]
            row["rest_shift_mm"] = np.median(material[30] - material[i])
            row["skin_rise_mm"] = row["mark_z_mm"] - rows[30]["mark_z_mm"]
            row["center_rise_mm"] = row["center_mm"] - rows[30]["center_mm"]
    save(d / "frames.csv", rows)
    print(case, rows[120], flush=True)


if __name__ == "__main__":
    for name in sys.argv[4:]:
        measure(*map(Path, sys.argv[1:4]), name)
