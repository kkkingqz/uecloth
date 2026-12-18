"""Build an offline Studio. Browser decodes only the selected pair, including the legacy lab."""

import argparse
import csv
import base64
import hashlib
import json
import os
import sys
import numpy as np
from pathlib import Path

from blocks import BlockWriter

here = Path(__file__).resolve().parent
studio = here.parent / "BodyTuning"
material = here.parent / "DenseMaterial"
store = Path("pack")
legacy = Path(os.environ["PREVIOUS_MATERIAL"]) / "SF7_Studio.html"


def extract():
    # Keep the measured material response basis, never copy executable code from an HTML file.
    raw = legacy.read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "87fc2ff613683c3b1855526b07a7fc4fba54e6a0c0b1e212339e57a5085f145e"
    )
    start = raw.index(b"const source=") + len(b"const source=")
    src = json.loads(raw[start : raw.index(b";", start)])
    assert (src["n"], src["steps"], src["nc"]) == (68558, 437, 4252)
    w = BlockWriter(store, "S-free")
    for name, data in src["blobs"].items():
        w.store(name, base64.b64decode(data, validate=True))
    w.save(steps=437, stats={})


def mark_uv(body, record):
    """Tag actual pattern-axis violations on each triangle before rounding the mesh."""
    sys.path.insert(0, str(here.parents[1] / "Tee"))
    from common import Metric

    metric = Metric(Path(os.environ["P0"]))
    folder = Path(body) / "tee"
    start = int(np.load(folder / "garment.npz")["n"])
    cloth = np.load(folder / "trajectory.npz")["x"][:, start:].astype(float) * 100
    mask = np.stack([(metric.stretch(frame) > metric.scale).any(axis=1) for frame in cloth])
    writer = BlockWriter(store, body + "-tee")
    writer.add("overUV", mask, "u1")
    record["blocks"].update(writer.index)
    record["stats"]["overUV"] = mask.sum(1).tolist()


def belt_motion(body, record):
    root = Path(body)
    rig = np.load(
        (Path(os.environ["DENSE"]) if body == "S" else Path(os.environ["j"]) / body) / "rig.npz"
    )
    poses = np.load(root / "targets.npz")
    k = list(rig["labels"]).index("root")
    pelvis = (poses["m"][:, k] @ np.r_[rig["bone_heads_cm"][k], 1])[:, 2] * 10
    with (store / (body + "-skirt.csv")).open() as stream:
        relative = np.array([float(row["belt_z_mm"]) for row in csv.DictReader(stream)]) - pelvis
    record["stats"]["rise"] = np.round(relative - relative[0], 1).tolist()


def build(preview):
    catalog = {}
    for body in "SBT":
        for item in ("tee", "skirt", "free"):
            key = body + "-" + item
            path = store / (key + ".json")
            if preview and not path.exists():
                continue
            record = json.loads(path.read_text())
            if item != "free":
                assert record["stats"]["pattern"] == catalog.get("S-" + item, record)["stats"]["pattern"]
            if item == "tee":
                mark_uv(body, record)
            if item == "skirt":
                belt_motion(body, record)
            catalog[key] = record
    legacy_blocks = catalog["S-free"]["blocks"]
    for key, scene in catalog.items():
        b = scene["blocks"]
        for name in ("weights", "live", "highTri"):
            assert b[name] == legacy_blocks[name], (name, key)
        b.update({name: legacy_blocks[name] for name in ("tri", "edges")})
    html = (studio / "studio.html").read_text()
    begin = html.index("<p>«Сетка")
    end = html.index("</details>", begin)
    html = (
        html[:begin]
        + (here / "help.html").read_text()
        + (material / "help.html").read_text()
        + html[end:]
    )
    html = html.replace(
        "</style>",
        (material / "dense.css").read_text() + (here / "wardrobe.css").read_text() + "</style>",
    )
    html = html.replace("Загрузка геометрии Anny S…", "Подготовка SF7 Studio…")
    html = html.replace("Настройка мягких тканей", "Тело и одежда")
    html = html.replace("</header>", "</header>" + (here / "choices.html").read_text())
    html = html.replace("/*RENDER*/", (studio / "render.js").read_text())
    html = html.replace(
        "/*MODEL*/", (material / "material.js").read_text() + (studio / "model.js").read_text()
    )
    html = html.replace("/*APP*/", (here / "wardrobe.js").read_text() + (studio / "app.js").read_text())
    meta = {
        "wardrobe": True,
        "material": True,
        "n": 68558,
        "nh": 68558,
        "nc": 4252,
        "steps": 437,
        "catalog": catalog,
    }
    html = html.replace("/*SCENE*/", json.dumps(meta, separators=(",", ":")))
    a, b = html.split("<script>")
    out = Path("Preview.html" if preview else "SF7_Studio.html")
    blocks = sorted({digest for scene in catalog.values() for digest in scene["blocks"].values()})
    with out.open("wb") as stream:
        stream.write(a.encode())
        for digest in blocks:
            raw = (store / digest).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == digest
            stream.write(f'<script type="application/octet-stream" id="bin-{digest}">'.encode())
            stream.write(base64.b64encode(raw))
            stream.write(b"</script>\n")
        stream.write(b"<script>")
        stream.write(b.encode())
    print(out, out.stat().st_size, len(blocks), list(catalog))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract", action="store_true")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.extract:
        extract()
    else:
        build(args.preview)
