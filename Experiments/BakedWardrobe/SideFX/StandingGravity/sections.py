"""Plot measured intersections of the P0 and settled skin with three sagittal planes."""

import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def section(v, f, plane):
    pts = v[f]
    left = pts[:, :, 0] < plane
    p = pts[left.any(1) & ~left.all(1)]
    q = np.roll(p, -1, axis=1)
    i = (p[:, :, 0] < plane) != (q[:, :, 0] < plane)
    a, b = p[i], q[i]
    t = (plane - a[:, 0]) / (b[:, 0] - a[:, 0])
    return (a[:, 1:] + t[:, None] * (b - a)[:, 1:]).reshape(-1, 2, 2)


def font(size):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)


def profile(d, positions, tag):
    segments = section(positions, d["faces"], 90.0)
    results = []
    for depth in [150, 160, 170]:
        a, b = segments[(segments[:, :, 0] < -depth).sum(1) == 1].transpose(1, 0, 2)
        z = a[:, 1] + (b[:, 1] - a[:, 1]) * (-depth - a[:, 0]) / (b[:, 0] - a[:, 0])
        lower, upper = np.sort(z[(z > 170) & (z < 360)])
        results.append(
            {"case": tag, "x_mm": 90, "y_mm": -depth, "lower_z_mm": lower, "upper_z_mm": upper}
        )
    return results


def profiles():
    from measure import table

    d = np.load(Path(os.environ["SF70"]) / "rig.npz")
    rest = d["vertices_cm"] * 10
    base = profile(d, rest, "P0")
    rows = base.copy()
    for tag in ("medium", "strong", "strong_dense", "strong_dense_vent"):
        tr = np.load(Path(tag) / "trajectory.npz")
        p = rest.copy()
        p[tr["ids"]] = tr["x"][120, : len(tr["ids"])] * 1000
        rows.extend(profile(d, p, tag))
    for i, row in enumerate(rows):
        row["down_mm"] = base[i % len(base)]["lower_z_mm"] - row["lower_z_mm"]
    table("chest_section.csv", rows)


def plot(names):
    d = np.load(Path(os.environ["SF70"]) / "rig.npz")
    rest = d["vertices_cm"] * 10
    palette = ["#ecf1ff", "#4ed9ed", "#ffb452"]
    bg = "#0f1c30"
    img = Image.new("RGB", (1800, 1120), bg)
    canvas = ImageDraw.Draw(img)

    def text(x, y, label, size, color="#ecf1ff", anchor="mm"):
        canvas.text((x, y), label, font=font(size), fill=color, anchor=anchor)

    text(75, 63, "SF7.1    /    Anny S     •     Изменение контура под весом", 39, anchor="lm")
    rows = [rest]
    for name in names:
        s = np.load(Path(name) / "trajectory.npz")
        v = rest.copy()
        v[s["ids"]] = s["x"][120, : len(s["ids"])] * 1000
        rows.append(v)
    for x, label, col in zip(
        [82, 514, 1070], ["Исходная форма", "Умеренная подвижность", "Мягкая тяжёлая оболочка"], palette
    ):
        canvas.line((x, 137, x + 65, 137), fill=col, width=5)
        text(x + 82, 137, label, 26, col, "lm")
    for i, (name, plane, sign, h0, depth) in enumerate(
        [("Грудь", 90, -1, 170, 80), ("Живот", 40, -1, -15, 63), ("Ягодицы", 90, 1, -148, 0)]
    ):
        px = 70 + i * 570
        text(px + 250, 216, f"{name}    /    X = {plane} мм", 25)
        tile = Image.new("RGB", (500, 760), "#13243a")
        draw = ImageDraw.Draw(tile)
        for u in range(0, 501, 40):
            draw.line((u, 0, u, 760), fill="#233a55", width=1)
        for z in range(0, 761, 40):
            draw.line((0, z, 500, z), fill="#233a55", width=1)
        for p, col in zip(rows, palette):
            seg = section(p, d["faces"], plane)
            seg[:, :, 0] = (seg[:, :, 0] * sign - depth) * 4
            seg[:, :, 1] = 760 - (seg[:, :, 1] - h0) * 4
            for a, b in seg:
                draw.line([tuple(a), tuple(b)], fill=col, width=4)
        img.paste(tile, (px, 258))
    text(
        900,
        1075,
        "Через 2 с     •     Шаг сетки 10 мм     •     Вверх по вертикали, наружу вправо     •     Одинаковый масштаб осей",
        24,
        "#bed2ed",
    )
    img.save("SF7_1_Sections.png")


if __name__ == "__main__":
    import sys

    if "--measure" in sys.argv:
        profiles()
    else:
        plot(["medium", "strong_dense"])
