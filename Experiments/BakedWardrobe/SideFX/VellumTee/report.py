"""SF4. Compare measured 60 Hz poses, excluding the 30 lead-in frames."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from model import Model, table


def read(file):
    with file.open() as fp:
        return list(csv.DictReader(fp))


def report(p0, p1, job):
    out = job / "summary"
    out.mkdir(exist_ok=True)
    old = Path(__file__).resolve().parents[4] / "Docs/Reports/BakedWardrobe"
    prior = read(old / "P1_5/comparison.csv")
    delta = {
        (row["body"], row["case"]): row["hem_change_mm"]
        for f in ("P1_4", "P1_5")
        for row in read(old / f / "runs.csv")
    }
    comparisons = []
    all_frames = []
    runs = []
    for k in ("S", "B"):
        model = Model(p0, p1, k)
        g = model.g
        for row in prior:
            if row["body"] == k and row["case"] in ("open", "480-local", "480-shell", "480-fineShell"):
                comparisons.append(dict(row, hem_change_mm=delta.get((k, row["case"]), "")))
        for case in ["baseline", "slide"] if k == "S" else ["baseline"]:
            folder = job / case / k
            meta = json.loads((folder / "audit.json").read_text())
            status = json.loads((folder / "exit.json").read_text())
            assert (
                status["exit"] == 0
                and meta["frames"] == 211
                and meta["solver"]["friction"] == int(case == "baseline")
            )
            rows = read(folder / "frames.csv")
            b = read(folder / "blender.csv")
            assert len(rows) == len(b) == 211 and [int(r["index"]) for r in rows] == list(range(211))
            assert [int(r["phase"]) for r in rows[30:]] == list(range(181))
            all_frames.extend(dict(case=case, **a) for a in rows)
            track = rows[30:]
            top = track[90]
            assert float(top["angle"]) == 113
            peak = lambda key, track=track: max(float(x[key]) for x in track)
            count = lambda key, track=track: sum(int(x[key]) > 0 for x in track)
            comparisons.append(
                {
                    "body": k,
                    "case": case,
                    "source": "Vellum",
                    "frames": 181,
                    "complete": 1,
                    "max_ratio": peak("ratio"),
                    "over": count("over"),
                    "max_faces": int(peak("faces")),
                    "shear95": peak("shear95"),
                    "hits": count("hits"),
                    "folds": count("folds"),
                    "cuff_mm": top["cuff_mm"],
                    "side_mm": top["side_mm"],
                    "hem_mm": top["hem_mm"],
                    "return95_mm": track[-1]["drift95_mm"],
                    "hem_change_mm": round(float(top["hem_mm"]) - float(track[0]["hem_mm"]), 3),
                }
            )
            x = np.load(folder / "shirt_cm.npy")
            ratio = (g.stretch(x[120]) / g.scale).max(1)
            center = g.form[g.tri].mean(1)
            lateral = (abs(center[:, 0]) >= 14) & (center[:, 2] >= 35)
            hits = [r for r in track if int(r["hits"])]
            worst = max(track, key=lambda r: float(r["sampled_mm"]))
            tele = json.loads((folder / "telemetry.json").read_text())["data"]
            runs.append(
                {
                    "body": k,
                    "case": case,
                    "first_hit": hits[0]["phase"] if hits else "",
                    "peak_sample_mm": peak("sampled_mm"),
                    "peak_face": worst["worst_face"],
                    "peak_phase": worst["phase"] if hits else "",
                    "target_hits": count("target_hits"),
                    "settle_hits": sum(int(r["hits"]) > 0 for r in rows[:30]),
                    "settle_folds": sum(int(r["folds"]) > 0 for r in rows[:30]),
                    "min_gap_mm": min(float(r["gap_min_mm"]) for r in track),
                    "median_gap_top_mm": top["gap_median_mm"],
                    "top_faces": int((ratio > 1).sum()),
                    "top_upper_faces": int(((ratio > 1) & (center[:, 2] >= 35)).sum()),
                    "top_lower_faces": int(((ratio > 1) & (center[:, 2] < 20)).sum()),
                    "top_ratio95": round(float(np.percentile(ratio, 95)), 6),
                    "settled_faces": int(track[0]["faces"]),
                    "first_angle": hits[0]["angle"] if hits else "",
                    "deepest_ids": " ".join(
                        sorted({r["worst_face"] for r in hits if int(r["worst_face"]) >= 0})
                    ),
                    "top_lateral_faces": int(((ratio > 1) & lateral).sum()),
                    "max_across": peak("across"),
                    "max_along": peak("along"),
                    "top_shear95": top["shear95"],
                    "start_speed_mm_s": track[0]["speed_mm_s"],
                    "final_speed_mm_s": track[-1]["speed_mm_s"],
                    "start_hem_mm": track[0]["hem_mm"],
                    "end_hem_mm": track[-1]["hem_mm"],
                    "unwrapped": sum(not int(r["wrapped"]) for r in b),
                    "blender_hits": sum(int(r["hits"]) > 0 for r in b[30:]),
                    "blender_folds": sum(int(r["folds"]) > 0 for r in b[30:]),
                    "abc_error_mm": max(float(r["error_mm"]) for r in b),
                    "uv_error": max(float(r["uv_max"]) for r in b),
                    "abc_bytes": (folder / "tee.abc").stat().st_size,
                    "cook_s": round(meta["cook_s"], 3),
                    "elapsed_s": round(status["elapsed_s"], 3),
                    "gpu_mib": max(r["process_mib"] or 0 for r in tele),
                }
            )
            for key in ("cook_s", "loop_s", "export_s", "rss_mib"):
                meta.pop(key)
            (out / f"{case}_{k}.json").write_text(json.dumps(meta, indent=2) + "\n")
    for key, data in [("runs", runs), ("frames", all_frames), ("comparison", comparisons)]:
        table(out / (key + ".csv"), data)


if __name__ == "__main__":
    report(*map(Path, sys.argv[1:]))
