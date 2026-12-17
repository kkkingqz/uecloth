"""Embedded SOP for discrete 60 Hz source poses, original binding and indices."""

from pathlib import Path

import hou
import numpy as np

folder = Path(hou.expandString("$HIP"))
g = hou.pwd().geometry()
key = hou.pwd().name()
with np.load(folder / "Playback.npz") as data:
    i = max(0, min(round(hou.frame()) - 1, len(data["pose"]) - 1))
    t = data["transform"][data["pose"][i]]
    p = data[key + "_mm"] * 0.1
    ids = data[key + "_indices"]
    w = data[key + "_weights"]
    w = w / w.sum(axis=1, keepdims=True)
    x = np.einsum("nkij,nk,nj->ni", t[ids], w, np.column_stack([p, np.ones(len(p))]))
    g.createPoints((x[:, [0, 2, 1]] * [0.01, 0.01, -0.01]).tolist())
    g.createPolygons(data[key + "_faces"][:, ::-1].tolist())
    if key == "Skin":
        for field in ("compression", "mobility", "depth_mm"):
            g.addAttrib(hou.attribType.Point, field, 0.0)
            g.setPointFloatAttribValuesFromString(field, data[field].astype("f").tobytes())
