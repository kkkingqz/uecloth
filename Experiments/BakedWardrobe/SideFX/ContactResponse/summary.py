"""Small reproducible comparison tables from existing physical runs and the 347 controls."""

import csv
import json
from pathlib import Path

import numpy as np

# isort: split
from rims import measure


def read(run, kind):
    return np.genfromtxt(Path(run) / (kind + ".csv"), delimiter=",", names=True)


def save(name, rows):
    with open(name + ".csv", "w") as fp:
        out = csv.DictWriter(fp, fieldnames=rows[0].keys(), lineterminator="\n")
        out.writeheader()
        for row in rows:
            out.writerow(
                {
                    k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v
                    for k, v in row.items()
                }
            )


def checks(name):
    folder = Path(name)
    if not name.endswith("_fast"):
        meta = json.loads((folder / "audit.json").read_text())
        assert json.loads((folder / "exit.json").read_text())["exit"] == 0
        # tape reads the merged constraint node directly to check the primitive count.
        # The standard merge of body and free cloth has two optional attributes on one input.
        for message in meta["warnings"]:
            assert (
                name == "tape"
                and message.startswith("A mis-match of attributes on the inputs")
                and message.endswith("restvector, matchanimation.")
            ), message
        assert meta["counts"]["pressure"] == (3 if name.startswith("split") else 1)
    hits = read(name, "pairs")
    assert len(hits) == 169
    return {
        k + s: int(method(hits[k]))
        for k in ["new_self", "core", "contact", "cloth_self"]
        for s, method in [("_peak", np.max), ("_frames", np.count_nonzero)]
    }


def volumes():
    rows = []
    for name in ("strip_fast", "rim", "split", "front_fast", "splitfront"):
        with open(name + "/result.csv") as f:
            row = next(csv.DictReader(f))
        fields = (
            "center_mm",
            "bulge_low95_mm",
            "bulge_high95_mm",
            "in_ml",
            "out_ml",
            "adjacent_out_ml",
            "remote_out_ml",
            "load_left_ml",
            "load_right_ml",
            "load_body_ml",
            "change_ml",
            "settle_total_ml",
            "free_vs_global_mm",
            "last_6_frames_mm",
            "lid_peak",
        )
        rows.append({"run": name, **{k: float(row[k]) for k in fields}, **checks(name)})
    save("compartments", rows)


def overlay():
    rows = []
    for name in ("pulse", "display/pulse", "weighted"):
        hits = read(name, "pairs")
        assert len(hits) == 169
        for phase, section in [("before", hits[:67]), ("load", hits[67:103]), ("release", hits[103:])]:
            pairs = section["contact"]
            rows.append(
                {
                    "run": name,
                    "phase": phase,
                    "frames": len(pairs),
                    "hits": np.count_nonzero(pairs),
                    "peak": int(max(pairs)),
                    "pairs": int(sum(pairs)),
                }
            )
    save("overlay", rows)


def pulses():
    rows = []
    for name in ("pulse", "weighted"):
        f = read(name, "pulse")
        force = read(name, "force")
        hits = read(name, "pairs")[67:103]
        rows.append(
            dict(
                run=name,
                skin_accel_peak=max(-min(force["body_min"]), max(force["body_max"])),
                cloth_accel_peak=max(-min(force["garment_min"]), max(force["garment_max"])),
                min_near_points=int(min(hits["cloth_near"])),
                max_closest_mm=max(hits["nearest_mm"]),
                before_peak_mm=max(f["chest_mm"][:67]),
                driven_peak_mm=max(f["chest_mm"][67:103]),
                driven_p95_mm=max(f["p95_mm"][67:103]),
                release_peak_mm=max(f["chest_mm"][103:]),
                last_mm=f["chest_mm"][-1],
                **checks(name),
            )
        )
    save("pulse_response", rows)


def hip_outline():
    """Approximate the unloaded convex girth by integrating 360 support directions."""
    with np.load("strip_fast/trajectory.npz") as run:
        skin = run["x"][30, : len(run["ids"])] * 1000
    u = np.arange(360) * np.pi / 180
    rows = []
    for h in range(110, -221, -5):
        strip = skin[(abs(skin[:, 2] - h) < 8) & (abs(skin[:, 0]) < 260), :2]
        radii = (strip @ np.stack([np.cos(u), np.sin(u)])).max(0)
        rows.append({"height_mm": h, "perimeter_mm": radii.mean() * 2 * np.pi})
    save("hip_outline", rows)


def retention():
    rows, trajectories = [], []
    for name in ("wide", "hip", "smooth", "band", "waist", "firm", "light", "tape"):
        d = read(name, "skirt")
        pairs = read(name, "pairs")
        assert pairs["contact"][0] == pairs["cloth_self"][0] == 0
        observed = read(name, "force")
        np.testing.assert_allclose(observed["body_min"], observed["garment_min"])
        np.testing.assert_allclose(observed["body_max"], observed["garment_max"])
        spec = json.loads(Path(name, "audit.json").read_text())["settings"]["solve"]
        assert spec["static_threshold"] == spec["dynamic_scale"] == (0.0 if name == "smooth" else 0.3)
        assert spec["friction"] == int(name != "smooth")
        assert spec["selffriction"] == int(name != "smooth")
        lost = np.flatnonzero(d["high_mm"] < -220)
        end = int(lost[0]) + 1 if len(lost) else len(d)
        for f in d[:end]:
            trajectories.append(
                {
                    "run": name,
                    "frame": int(f["frame"]),
                    **{
                        key: f[key]
                        for key in (
                            "drop_mm",
                            "opening_mm",
                            "tilt_mm",
                            "front_mm",
                            "back_mm",
                            "strain95_pct",
                        )
                    },
                }
            )
        with np.load(name + "/garment.npz") as garment:
            rest_points = garment["rest"]
            edge = rest_points[rest_points[:, 2] == rest_points[:, 2].max()]
            rest = round(1000 * np.linalg.norm(edge - np.roll(edge, 1, axis=0), axis=1).sum())
        band = name in ("band", "firm")
        if band:
            assert json.loads(Path(name, "reinforcement.json").read_text()) == {
                "edges": 520,
                "stiffness": 1000000,
            }
        first = np.flatnonzero(pairs["contact"] > 0)
        if name in ("tape", "light"):
            panel = json.loads(Path(name, "panel.json").read_text())
            assert panel["links"] == (520 if name == "tape" else 0)
            assert (panel["total_g"] < panel["original_g"]) == (name == "light")
        if band or name in ("smooth", "tape", "light"):
            other = "waist" if rest == 800 else "hip"
            with np.load(name + "/garment.npz") as a, np.load(other + "/garment.npz") as b:
                for key in a.files:
                    np.testing.assert_array_equal(a[key], b[key])
        with np.load(name + "/trajectory.npz") as data:
            skin = data["x"][:end, : len(data["ids"])].astype(float) * 1000
        local = (abs(skin[0, :, 0]) < 260) & (skin[0, :, 2] > -200) & (skin[0, :, 2] < 140)
        displacement = np.linalg.norm(skin[:, local] - skin[0, local], axis=2)
        early = displacement[1:87]
        rows.append(
            dict(
                run=name,
                opening_rest_mm=rest,
                extra_links=520 if name == "tape" else 0,
                panel_mass_factor=0.2 if name == "light" else 1,
                band_stiffness=1e6 if band else 1e3,
                early_skin_peak_mm=early.max(),
                early_skin_peak95_mm=np.percentile(early, 95, axis=1).max(),
                peak_strain95_pct=max(d["strain95_pct"][:end]),
                peak_opening_mm=max(d["opening_mm"][:end]),
                pre_loss_contacts=int(np.count_nonzero(pairs["contact"][:end])),
                first_contact_frame=int(first[0]) if len(first) else "",
                clearance_mm=pairs["nearest_mm"][0],
                friction=spec["dynamic_scale"],
                opening_end_mm=d["opening_mm"][-1],
                initial_mm=d["opening_mm"][0],
                before_mm=d["opening_mm"][86],
                drop_before_mm=d["drop_mm"][86],
                drop_end_mm=d["drop_mm"][-1],
                pulse_shift_mm=max(abs(d["drop_mm"][87:123] - d["drop_mm"][86])),
                tail_drift_mm=d["drop_mm"][-1] - d["drop_mm"][-31],
                tilt_end_mm=d["tilt_mm"][-1],
                below_hips_frame=int(lost[0]) if len(lost) else "",
                strain95_end_pct=d["strain95_pct"][-1],
                **checks(name),
            )
        )
        if len(lost):
            for key in (
                "opening_end_mm",
                "drop_end_mm",
                "tail_drift_mm",
                "tilt_end_mm",
                "strain95_end_pct",
            ):
                rows[-1][key] = ""
            if lost[0] <= 122:
                rows[-1]["pulse_shift_mm"] = ""
            if lost[0] <= 86:
                rows[-1]["before_mm"] = rows[-1]["drop_before_mm"] = ""
    save("retention", rows)
    save("skirt_tracks", trajectories)


if __name__ == "__main__":
    volumes()
    save("rims", measure())
    pulses()
    overlay()
    hip_outline()
    retention()
