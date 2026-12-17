"""Consolidated motion checks and chest profiles for the SF7.0 comparison."""

import csv
import os
import sys
from pathlib import Path

import numpy as np
from model import read

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "StandingGravity"))
from measure import table
from PIL import Image, ImageDraw, ImageFont
from sections import section


def old_mesh():
    m = np.load(Path(os.environ["SF70"]) / "smooth" / "stand_core.npz")
    q = m["f4"]
    return m["v"] * 10, np.vstack([m["f3"], q[:, [0, 1, 2]], q[:, [0, 2, 3]]])


def shape():
    body = read("S")

    def mesh(k):
        d = np.load("S/" + k + ".npz")
        return d["v"], d["f"]

    surfaces = [(body["vertices_cm"] * 10, body["faces"]), old_mesh(), mesh("Reserve"), mesh("Minimum")]
    names = ["Кожа P0", "Ограничитель SF7.0", "Новый ограничитель", "Минимальное ядро"]
    colors = ["#e3e8fa", "#fdac57", "#24e8da", "#91a4da"]
    image = Image.new("RGB", (1710, 810), "#101d30")
    draw = ImageDraw.Draw(image)

    def text(x, y, s, size, anchor="lm"):
        draw.text(
            (x, y),
            s,
            fill="#f2f5ff",
            font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size),
            anchor=anchor,
        )

    text(75, 61, "SF7   /   Anny S     •     Форма внутренней опоры в стойке", 38)
    for i, x in enumerate([75, 350, 804, 1280]):
        draw.line((x, 133, x + 60, 133), fill=colors[i], width=5)
        text(x + 79, 133, names[i], 25)
    data = []
    for k, (height, label) in enumerate([(271.1, "Грудь"), (113.6, "Талия"), (-64.2, "Таз")]):
        start = 70 + 535 * k
        text(start + 250, 202, label, 30, "mm")
        tile = Image.new("RGB", (500, 470), "#14253d")
        lines = ImageDraw.Draw(tile)
        for x in range(10, 501, 24):
            lines.line((x, 0, x, 470), fill="#253c59")
        for y in range(0, 471, 24):
            lines.line((0, y, 500, y), fill="#253c59")
        for tag, ((v, f), color) in enumerate(zip(surfaces, colors)):
            segments = section(v[:, [2, 0, 1]], f, height)
            # Do not include the arms in the trunk depth.
            for x0 in (0, 40, 80, 90, 110):
                a, b = segments[(segments[:, :, 0] < x0).sum(1) == 1].transpose(1, 0, 2)
                y = a[:, 1] + (b[:, 1] - a[:, 1]) * (x0 - a[:, 0]) / (b[:, 0] - a[:, 0])
                if len(y):
                    data.append(
                        {
                            "layer": ["skin", "previous", "reserve", "minimum"][tag],
                            "z_mm": height,
                            "x_mm": x0,
                            "front_mm": -y.min(),
                            "back_mm": y.max(),
                        }
                    )
            for a, b in segments * [1.2, -1.2] + [250, 192]:
                lines.line((tuple(a), tuple(b)), fill=color, width=4)
        image.paste(tile, (start, 245))
    text(
        855, 765, "Сечение поперёк тела    •    Передняя сторона внизу    •    Шаг сетки 20 мм", 25, "mm"
    )
    table("profiles.csv", data)
    image.save("SF7_Adaptive_Sections.png")


def report():
    rows = []
    depth = []
    geometry = []
    timeline = []
    for body in "SBT":
        p = Path(body)
        for key in ["nearest_", "", "reserve_"]:
            with open(p / (key + "poses.csv")) as file:
                values = list(csv.DictReader(file))
            errors = np.array(
                [
                    [
                        int(row[k])
                        for k in [
                            "self_pairs",
                            "skin_pairs",
                            "minimum_pairs",
                            "minimum_skin_pairs",
                            "minimum_self_pairs",
                        ]
                    ]
                    for row in values
                ]
            )
            rows.append(
                {
                    "body": body,
                    "stage": key.rstrip("_") or "joints",
                    "frames": len(values),
                    "failed": errors.any(1).sum(),
                    "self_frames": (errors[:, 0] > 0).sum(),
                    "skin_frames": (errors[:, 1] > 0).sum(),
                    "minimum_frames": errors[:, 2:].any(1).sum(),
                }
            )
            if key == "reserve_":
                timeline.extend(
                    {"body": body, "clip": row["clip"], "frame": row["frame"], "scene": i + 1}
                    for i, row in enumerate(values)
                )
        with open(p / "reserve_geometry.csv") as file:
            geometry.extend(csv.DictReader(file))
        m = np.load(p / "maps.npz")
        z = np.load(p / "Reserve.npz")
        for name, weight in zip(m["regions"], m["weights_compression"].T):
            mask = (weight > 0.5) & (m["exclude"] < 0.5)
            if not mask.any():
                continue
            a = z["depth_mm"][mask]
            depth.append(
                {
                    "body": body,
                    "region": name,
                    "n": len(a),
                    "p05_mm": np.percentile(a, 5),
                    "median_mm": np.median(a),
                    "p95_mm": np.percentile(a, 95),
                }
            )
    table("motion_summary.csv", rows)
    table("rest.csv", geometry)
    table("depth.csv", depth)
    table("timeline.csv", timeline)


if __name__ == "__main__":
    report()
    shape()
