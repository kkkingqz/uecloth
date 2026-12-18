"""Standalone dense viewer. Compress the time differences, not the mesh resolution."""

import base64
import gzip
import json
import os
from pathlib import Path

import numpy as np
from cases import CASES
from results import (
    data,
    faces,
    idx,
    live,
    moving_edges,
    reserve,
    solve_delta,
    targets,
    weights,
)

# isort: split
from scene import arm_weights, frames

here = Path(__file__).resolve().parent
studio = here.parent / "BodyTuning"
blobs = {}


def add(name, x, dtype="i2", temporal=False):
    if dtype == "i2":
        x = np.rint(x * 20)
        assert np.isfinite(x).all() and np.abs(x).max() < 32767
    x = np.ascontiguousarray(x, dtype="<" + dtype)
    if temporal:
        x = np.diff(x, axis=0, prepend=np.zeros_like(x[:1]))
        # Two byte planes compress long, slow settling segments more efficiently.
        x = x.reshape(-1).view("u1").reshape(-1, 2).T
    payload = gzip.compress(x.tobytes(), compresslevel=3, mtime=0)
    blobs[name] = base64.b64encode(payload).decode("ascii")
    print(name, len(payload), flush=True)


def geometry():
    p, c = targets("main")
    p0, c0 = targets("gated")
    coarse = np.load(Path(os.environ["SF70_BASE"]) / "rig.npz")
    add("tri", coarse["faces"], "u2")
    add("highTri", faces, "u4")
    add("innerTri", reserve["f"], "u2")
    add("edges", moving_edges, "u4")
    add("live", live, "u4")
    add("poses", idx, "u2")
    add("frames", frames(data["m"]), "f4")
    add("weights", weights, "f4")
    add("mask", arm_weights(live), "f4")
    add("tail", data["tail"], "u2")
    add("pose", p, temporal=True)
    add("inner", c, temporal=True)
    add("oldPose", p0 - p)
    add("oldInner", c0 - c)
    return {"material": True, "n": p.shape[1], "nh": p.shape[1], "nc": c.shape[1], "steps": len(idx)}


def render(info, output):
    html = (studio / "studio.html").read_text()
    begin = html.index("<p>«Сетка")
    end = html.index("</details>", begin)
    html = html[:begin] + (here / "help.html").read_text() + html[end:]
    html = html.replace("</style>", (here / "dense.css").read_text() + "</style>")
    for key, file in [("MODEL", "model.js"), ("RENDER", "render.js"), ("APP", "app.js")]:
        html = html.replace("/*" + key + "*/", (studio / file).read_text())
    html = html.replace("/*SCENE*/;", "/*SCENE*/;\n" + (here / "material.js").read_text())
    a, b = html.split("/*SCENE*/")
    with Path(output).open("w") as out:
        out.write(a)
        json.dump(dict(**info, blocks=len(blobs), blobs=blobs), out, separators=(",", ":"))
        out.write(b)


def build():
    info = geometry()
    base = solve_delta("main")
    add("knees", base, temporal=True)
    for name in CASES:
        if name == "main":
            continue
        delta = solve_delta(name)
        delta -= base
        add(name, delta, temporal=True)
    render(info, "SF7_Studio.html")


if __name__ == "__main__":
    build()
