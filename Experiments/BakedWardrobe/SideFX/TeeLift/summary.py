"""Frame zero in the tables corresponds to frame one in Blender."""

import csv
import json
import sys
from pathlib import Path


def save(name, rows):
    with open(name, "w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


summary = []
poses = []
controls = []
for name in sys.argv[1:]:
    d = Path(name)
    with (d / "frames.csv").open() as fp:
        rows = list(csv.DictReader(fp))
    assert len(rows) == 211 and [int(r["phase"]) for r in rows] == [max(0, i - 30) for i in range(211)]
    audit = json.loads((d / "audit.json").read_text())
    telemetry = json.loads((d / "telemetry.json").read_text())
    solver = audit["tee"]["solver"]

    def frames(key, rows=rows):
        return sum(float(r[key]) > 0 for r in rows[30:])

    def peak(key, rows=rows):
        return max(abs(float(r[key])) for r in rows[30:])

    first, top, last = rows[30], rows[120], rows[210]
    common = {
        "case": name,
        "substeps": solver["substeps"],
        "sm_samples": sum(1 for r in telemetry["data"] if r["sample"] and r["sample"][1] > 0),
        "elapsed": round(json.loads((d / "exit.json").read_text())["elapsed_s"], 2),
        "skin_hit_frames": frames("skin_pairs"),
        "max_turned": peak("rotated"),
        "settle_mark": first["mark_z_mm"],
        "top_mark": top["mark_z_mm"],
        "mark_motion": top["mark_motion_mm"],
        "inward": top["inward_mm"],
        "top_center": top["center_mm"],
        "volume_pct": top["volume_pct"],
        "max_volume_pct": peak("volume_pct"),
    }
    if "bare" in name:
        controls.append(
            dict(
                **common,
                settle_free=first["free_z_mm"],
                top_free=top["free_z_mm"],
                volume_ml=first["volume_ml"],
            )
        )
        continue
    summary.append(
        dict(
            **common,
            friction=solver["friction"],
            start_hits=sum(int(r["hits"]) > 0 for r in rows[:30]),
            hits=frames("hits"),
            chest_hits=frames("chest_pairs"),
            folds=frames("folds"),
            depth=peak("depth_mm"),
            first_hit=next((r["phase"] for r in rows[30:] if int(r["hits"])), ""),
            hem0=first["hem_mm"],
            hem90=top["hem_mm"],
            rise=top["rise_mm"],
            max_rise=max(float(r["rise_mm"]) for r in rows[30:]),
            end=last["rise_mm"],
            hem_front=top["hem_front_mm"],
            hem_back=top["hem_back_mm"],
            cuff=top["cuff_mm"],
            side=top["side_mm"],
            front=top["front_mm"],
            back=top["back_mm"],
            skin_rise=top["skin_rise_mm"],
            center_rise=top["center_rise_mm"],
            gap0=first["gap_mm"],
            gap90=top["gap_mm"],
            rest_shift=top["rest_shift_mm"],
            max_ratio=peak("ratio"),
            top_faces=top["over_faces"],
            return95=last["drift95_mm"],
        )
    )
    poses.extend(rows[i] for i in [0, 30, 60, 75, 90, 120, 150, 165, 180, 210])
save("summary.csv", summary)
save("unloaded.csv", controls)
save("poses.csv", poses)
