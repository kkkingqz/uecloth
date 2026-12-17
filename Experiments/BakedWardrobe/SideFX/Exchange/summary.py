"""Consolidate the SF2 measurements without including host or license identifiers."""

import csv
import json
from pathlib import Path

import numpy as np

runs = [json.loads(row) for row in Path("produce.jsonl").read_text().splitlines()]
assert [run["op"] for run in runs] == ["create", "wave", "repeat"]
for run in runs:
    assert run["exit"] == 0 and run["released"] == 1
    lines = Path(run["op"] + ".log").read_text().splitlines()
    checks = [json.loads(line) for line in lines if line.startswith("{")]
    assert len(checks) == (5 if run["op"] == "create" else 4)
    assert all(
        c["category"] == "licenseCategoryType.Indie"
        and c["available"] == 0
        and not c["ui"]
        and c["version"] == "22.0.508"
        for c in checks
    )
    dest = "static" if run["op"] == "create" else run["op"]
    (export,) = [line.split() for line in lines if line.startswith("export ")]
    assert export[1] == dest + ".abc" and int(export[2]) == Path(export[1]).stat().st_size
    run.update(cache=export[1], size_bytes=int(export[2]), export_s=round(float(export[4]), 4))

wave = np.load("wave.npy")
assert wave.shape == (100, 221, 3)
combined = []
for test in ("static", "wave", "repeat", "moved/reloaded"):
    expected = wave[:1] if test == "static" else wave
    np.testing.assert_array_equal(np.load(test + ".npy"), expected)
    with open(test + ".csv") as f:
        rows = list(csv.DictReader(f))
    assert [int(row["frame"]) for row in rows] == list(range(1, len(expected) + 1))
    combined.extend(rows)
with open("checks.csv", "w") as f:
    writer = csv.DictWriter(f, fieldnames=combined[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(combined)

with np.load("reference.npz") as ref:
    corners = {i: set() for i in range(wave.shape[1])}
    for vertex, uv in zip(ref["faces"].flat, ref["uv"].reshape(-1, 2)):
        corners[vertex].add(tuple(uv))
    split = sum(len(values) > 1 for values in corners.values())
    assert split == 13 and all(1 <= len(values) <= 2 for values in corners.values())
step = np.linalg.norm(np.diff(wave, axis=0), axis=2).max(axis=1) * 1000
travel = np.linalg.norm(wave[-1] - wave[0], axis=1) * 1000
assert "Verified preview 100 60.0" in Path("moved/preview.log").read_text()
assert len({img.read_bytes() for img in Path("moved").glob("frame-*.png")}) == 5
summary = {
    "scope": "SF2 synthetic mesh, no solver",
    "license_review": "INCONCLUSIVE_LICENSE",
    "houdini": "22.0.508",
    "blender": Path("check-wave.log").read_text().split("wave verified 100 frames ")[1].split()[0],
    "runs": runs,
    "frames": 100,
    "fps": 60,
    "vertices": 221,
    "triangles": 384,
    "uv_split_vertices": split,
    "maxima": {
        key: max(float(r[key]) for r in combined)
        for key in ("max_mm", "bbox_mm", "centroid_mm", "uv_max")
    },
    "max_vertex_step_range_mm": [round(float(s), 6) for s in (step.min(), step.max())],
    "first_to_last_max_mm": round(float(travel.max()), 6),
    "identical_abc_bytes": Path("wave.abc").read_bytes() == Path("repeat.abc").read_bytes(),
    "exact_decoded_repeat_and_relocation": True,
    "preview_frames": 100,
}
Path("summary.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary))
