"""Numerical fixtures for the measurement code and invariants between paired runs."""

import json
from pathlib import Path

import numpy as np
from measure import swept_ml, table, volume


def fixtures():
    p = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], dtype=float)
    f = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    np.testing.assert_allclose(volume(p, f), 1 / 6)
    for move, expected in [(p, 0), (p + [2, 4, -9], 0), (p * 2, 7 / 6), (p * 0.5, -7 / 48)]:
        swept = swept_ml(p[f], move[f])
        np.testing.assert_allclose(swept.sum(), expected, atol=1e-12)
        np.testing.assert_allclose(volume(move, f) - volume(p, f), expected, atol=1e-12)
    print("Volume checks passed")


def compare(left, right, changed):
    a, b = [Path(k) for k in (left, right)]
    configs = [json.loads((k / "audit.json").read_text()) for k in (a, b)]
    systems = []
    for c in configs:
        s = c["settings"]
        if changed == "gravity":
            s["solve"].pop("gravityy")
        if changed == "density":
            s["membrane"].pop("density")
        if changed == "pressure":
            s.pop("volume", None)
        if changed != "scale":
            s["scale"] = c["scale"]
        systems.append(s)
    assert systems[0] == systems[1]
    t, u = [np.load(k / "trajectory.npz") for k in (a, b)]
    for field in ("ids", "faces", "mobility"):
        np.testing.assert_array_equal(t[field], u[field])
    np.testing.assert_array_equal(t["x"][0], u["x"][0])
    if changed == "density":
        np.testing.assert_allclose(t["mass"] * (4 / 0.75), u["mass"], rtol=1.0e-5)
        np.testing.assert_allclose(t["stiffness"] * (4 / 0.75), u["stiffness"], rtol=1.0e-5)
    else:
        np.testing.assert_array_equal(t["mass"], u["mass"])
        if changed != "scale":
            np.testing.assert_array_equal(t["stiffness"], u["stiffness"])
    n = min(len(t["x"]), len(u["x"]))
    d = np.linalg.norm(t["x"][:n] - u["x"][:n], axis=-1)[:, t["mobility"] > 0] * 1000
    return {
        "first": left,
        "second": right,
        "control": changed,
        "frame": n - 1,
        "peak_mm": d.max(),
        "end_max_mm": d[-1].max(),
        "end_rms_mm": np.sqrt(np.mean(d[-1] ** 2)),
    }


if __name__ == "__main__":
    fixtures()
    rows = [
        compare(*pair)
        for pair in [
            ("zero", "medium", "gravity"),
            ("medium", "strong", "scale"),
            ("strong", "strong_dense", "density"),
            ("strong_dense", "strong_dense_vent", "pressure"),
        ]
    ]
    table("controls.csv", rows)
