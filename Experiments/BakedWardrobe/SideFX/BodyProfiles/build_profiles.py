"""Prepare B and T from P0 with S-compatible point IDs and body-specific Reserve shells."""

import json
import os
import sys
from pathlib import Path

import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d))
sys.path[:0] = [str(d / p) for p in ("BodyTuning", "AdaptiveCore", "BodyRig")]
from validate import closest, geometry, read, table
from BodyTuning.surface import apply, edges
from maps import config

dense = Path(os.environ["S_DENSE"])
template = dict(np.load(dense / "rig.npz"))
s = np.load(dense / "surface.npz")
mapping = s["start"], s["ids"], s["weight"]
reference = read("S")
w = template["region_weights"].astype(float)
zones = template["zones"]
settings = config()
np.testing.assert_array_equal(zones, list(settings))
np.testing.assert_allclose(apply(mapping, reference["vertices_cm"]), template["vertices_cm"], atol=1e-7)
edges(template["faces"])
rows = []
for name in ["S", "B", "T"]:
    coarse = read(name)
    for key in ["faces", "uv", "uv_faces", "labels", "indices", "weights"]:
        np.testing.assert_array_equal(coarse[key], reference[key])
    out = Path(name)
    mesh = {k: template[k] for k in ("uv", "uv_faces", "faces")}
    mesh["vertices_cm"] = apply(mapping, coarse["vertices_cm"])
    res = np.load(Path(os.environ["AC"]) / name / "Reserve.npz")
    np.testing.assert_array_equal(res["labels"], coarse["labels"])
    gap = -closest(res["v"], res["f"], mesh["vertices_cm"] * 10)[0]
    assert np.isfinite(gap).all()
    if name == "S":
        baseline = gap
    height = json.loads((Path(os.environ["P0"]) / name / "profile.json").read_text())["height_cm"]
    if name == "S":
        reference_height = height
    factors = np.ones(len(zones))
    targets = np.array([settings[k]["depth_mm"] for k in zones], float)
    mobile = np.array([settings[k]["mobility"] for k in zones], float)
    for region in dict.fromkeys(k.split(".")[0] for k in zones[1:]):
        cols = np.char.startswith(zones, region)
        mask = w[:, cols].sum(1) > 0.35
        local = np.median(gap[mask])
        factor = min(1.0, local / np.median(baseline[mask]) * reference_height / height)
        factors[cols] = factor
        rows.append(
            {
                "body": name,
                "region": region,
                "points": mask.sum(),
                "depth_mm": round(local, 3),
                "scale": round(factor, 5),
                "mobility": round(mobile[cols][0] * factor ** (2 / 3), 5),
                "target_mm": round(targets[cols][0] * factor, 3),
                "density_kg_m2": round(4 * factor, 4),
            }
        )
    # The Vellum support uses mobility**1.5, so the single-zone travel scales linearly.
    mobility = w @ (mobile * factors ** (2 / 3))
    if name == "S":
        np.testing.assert_allclose(mobility, template["mobility"], atol=2e-7)
        continue
    # Keep the original active footprint. No new disconnected membrane boundaries.
    np.testing.assert_array_equal(mobility > 0, template["mobility"] > 0)
    assert (gap[mobility > 0] > 0).all()
    out.mkdir(exist_ok=True)
    fraction = w[:, 1:].sum(1)
    mass_scale = np.divide(
        w[:, 1:] @ factors[1:], fraction, out=np.ones_like(fraction), where=fraction > 0
    )
    # Bone weights and UV topology match point for point on the P0 controls.
    dense_rig = {**coarse, **mesh, "indices": template["indices"], "weights": template["weights"]}
    dense_rig.update(
        body_id=name,
        zones=zones,
        region_weights=template["region_weights"],
        mobility=mobility.astype("f"),
        target_mm=np.minimum(w @ (targets * factors), np.maximum(gap, 0)).astype("f"),
        clearance_mm=gap.astype("f"),
        mass_scale=mass_scale.astype("f"),
        fps=60,
    )
    np.savez_compressed(out / "rig.npz", **dense_rig)
    np.savez_compressed(out / "surface.npz", start=mapping[0], ids=mapping[1], weight=mapping[2], **mesh)
    info = geometry(mesh["vertices_cm"] * 10, mesh["faces"])
    print(name, info, gap[mobility > 0].min(), flush=True)
    (out / "geometry.json").write_text(json.dumps(info, default=float, indent=2))
table(Path("regions.csv"), rows)
