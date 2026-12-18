"""Apply the Studio residual controls to fresh Vellum trajectories and compare against its preview."""

import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
from results import (
    active,
    affect,
    bake_arms,
    idx,
    lengths,
    live,
    moving_edges,
    rig,
    targets,
    volume,
    weights,
)
from studio_preset import read_preset

# isort: split
from evaluate import contacts, keys

cfg = read_preset("preset.json")
reference = Path(os.environ["PREVIOUS_MATERIAL"])
gain = weights @ np.array(cfg["amp"])
pose, core = targets("main" if cfg["knee"] else "gated")
chest = weights[:, 0] > 0.35


def project(delta):
    out = delta * gain[None, :, None]
    if cfg["cap"]:
        out = bake_arms(live, out, cfg["limit"])
    return out


def preview():
    # Recreate the signed 0.05 mm residuals in the existing HTML without repacking it.
    def residual(name):
        old, _ = targets(name)
        with np.load(reference / name / "trajectory.npz") as sim:
            assert np.array_equal(sim["ids"][active[sim["ids"]]], live)
            x = sim["x"][:, : len(sim["ids"])][:, active[sim["ids"]]]
        out = np.empty_like(x)
        for frame, j in enumerate(idx):
            out[frame] = x[frame].astype(float) * 1000 - old[j, live]
        return out

    base = residual("main")
    total = np.rint(base * 20)
    for name, a in [
        ("natural", (9 - cfg["gain"]) / 8),
        ("long", 1 - cfg["tail"] / 0.06),
        ("gated", int(not cfg["knee"])),
        ("stiff", (100 - cfg["stretch"]) / 100),
        ("firm", (100 - cfg["mobility"]) / 60),
        ("compress", (100 - cfg["volume"]) / 100),
    ]:
        if a:
            total += a * np.rint((residual(name) - base) * 20)
    return project(total * 0.05)


def save(path, rows):
    with path.open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def motion(raw, adjusted):
    estimate = preview()
    counts = {}
    peaks = {}
    lengths_ref = np.stack([lengths(x) for x in pose])
    vol_ref = np.array([volume(x) for x in pose])
    vol_patch = np.array([volume(x, affect) for x in pose])
    chest_edges = np.isin(moving_edges, live[chest]).all(1)
    for mode, delta in [("solver", raw), ("studio", adjusted)]:
        out = []
        stretch = []
        changes = []
        for i in range(0, len(idx), 16):
            batch = slice(i, i + 16)
            v = np.ascontiguousarray(pose[idx[batch]], float)
            c = np.ascontiguousarray(core[idx[batch]], float)
            w = v.copy()
            w[:, live] += delta[batch]
            out.append(contacts(v, c, w))
            for x, j in zip(w, idx[batch]):
                stretch.append(np.percentile((lengths(x) / lengths_ref[j] - 1)[chest_edges] * 100, 95))
                vol = vol_ref[j] + volume(x, affect) - vol_patch[j]
                changes.append((vol / vol_ref[idx[0]] - 1) * 100)
        peaks[mode + "_chest_strain95_pct"] = np.array(stretch)
        peaks[mode + "_abs_volume_change_pct"] = np.abs(changes)
        hits = np.concatenate(out)
        np.savetxt(
            mode + "_motion_contacts.csv",
            hits,
            fmt="%d",
            delimiter=",",
            header=",".join(keys),
            comments="",
        )
        counts[mode + "_self"] = hits[:, 6:9].sum(1)
        counts[mode + "_core"] = hits[:, 9:12].sum(1)
    for mode, delta in [
        ("solver", raw),
        ("studio", adjusted),
        ("preview", estimate),
        ("error", adjusted - estimate),
    ]:
        norm = np.linalg.norm(delta, axis=2)
        peaks[mode + "_mm"] = norm.max(1)
        peaks[mode + "_chest_mm"] = norm[:, chest].max(1)
    rows = [
        dict(
            frame=i,
            **{k: round(float(v[i]), 4) for k, v in peaks.items()},
            **{k: int(v[i]) for k, v in counts.items()},
        )
        for i in range(len(idx))
    ]
    save(Path("motion.csv"), rows)
    summary = []
    for clip, a, b in [
        ("standing", 120, 121),
        ("squats", 121, 261),
        ("turns", 261, 367),
        ("rest", 367, 437),
    ]:
        summary.append(
            dict(
                clip=clip,
                **{k: round(float(v[a:b].max()), 3) for k, v in peaks.items()},
                **{k + "_frames": int(np.count_nonzero(v[a:b])) for k, v in counts.items()},
            )
        )
    save(Path("motion_summary.csv"), summary)
    print(summary, flush=True)


def prepare(name):
    src = Path(name)
    dst = Path("display") / name
    dst.mkdir(parents=True, exist_ok=True)
    meta = json.loads((src / "audit.json").read_text())
    assert json.loads((src / "exit.json").read_text())["exit"] == 0
    assert np.isclose(meta["scale"], 0.025 * cfg["mobility"] / 100)
    for key in ("membrane", "volume", "chest_pressure"):
        if key not in meta["settings"]:
            continue
        params = meta["settings"][key]
        expected = 3 - cfg["stretch"] / 50 if key == "membrane" else -3 + 12 * cfg["volume"] / 100
        actual = params["stretchstiffness"] * 10 ** int(params["stretchstiffnessexp"])
        np.testing.assert_allclose(actual, 10**expected)
    with np.load(src / "trajectory.npz") as data:
        ids = data["ids"]
        mask = np.flatnonzero(active[ids])
        np.testing.assert_array_equal(ids[mask], live)
        x = data["x"].astype(float)
        m = data["mobility"]
        np.testing.assert_allclose(
            data["stiffness"],
            data["mass"] * 9.81 / np.maximum(0.00001, meta["scale"] * m**1.5),
            rtol=1.0e-5,
        )
        assert len(x) == meta["steps"] + 1 and np.isfinite(x).all()
        base = (
            pose[:, live][idx] if name == "main" else rig["vertices_cm"][live].astype(float)[None] * 10
        )
        raw = x[:, mask] * 1000 - base
        adjusted = project(raw)
        x[:, mask] = (base + adjusted) * 0.001
        np.savez(dst / "trajectory.npz", x=x.astype("f"), ids=ids, faces=data["faces"])
    for file in ("garment.npz", "chamber.npz"):
        if (src / file).is_file() and not (dst / file).exists():
            (dst / file).symlink_to((src / file).resolve())
    if name == "main":
        motion(raw, adjusted)
    print(name, "displayed", len(x), flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        prepare(name)
