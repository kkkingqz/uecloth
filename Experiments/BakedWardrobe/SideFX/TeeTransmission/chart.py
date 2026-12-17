"""Plot measured world-Z changes on the settled triangulation in front and rear views."""

import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

p0, job = map(Path, sys.argv[1:])
tri = np.load(p0 / "patterns/G1.npz")["faces"]
scale = 2
im = Image.new("RGB", (1560 * scale, 885 * scale), "#0c192a")
draw = ImageDraw.Draw(im)


def text(x, y, value, size=24, fill="#ebf1fb", bold=False, anchor="lm"):
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf"
    draw.text(
        (x * scale, y * scale),
        value,
        font=ImageFont.truetype(path, size * scale),
        fill=fill,
        anchor=anchor,
    )


stops = [0, 10, 30, 50, 70, 90, 120]
colors = np.array(
    [
        [52, 73, 155],
        [43, 113, 196],
        [32, 180, 202],
        [108, 216, 166],
        [253, 218, 111],
        [251, 143, 71],
        [219, 70, 72],
    ]
)


def color(value):
    return tuple(int(np.interp(value, stops, a)) for a in colors.T)


text(52, 53, "Куда передаётся движение рукава", 38, bold=True)
text(
    52,
    106,
    "Цвет показывает подъём ткани по вертикали от конца усадки до позы 113°. Геометрия показана до подъёма рук.",
    21,
    "#bacde5",
)
text(1505, 53, "TRP    /    SF4.1", 22, "#75cfdb", True, "rm")
for group, k in enumerate("SB"):
    x0 = group * 768 + 396
    x = np.load(job / f"ref{k}" / "shirt_cm.npy")
    dz = (x[120, :, 2] - x[30, :, 2]) * 10
    text(x0, 178, "Anny " + k, 31, bold=True, anchor="mm")
    for sign in (1, -1):
        center = x0 - sign * 182
        text(center, 231, "Спереди" if sign == 1 else "Сзади", 21, "#bacde5", anchor="mm")
        p = x[30]
        xy = np.column_stack([center + sign * p[:, 0] * 5.95, 604 - p[:, 2] * 5.95]) * scale
        for f in np.argsort(-sign * p[tri, 1].mean(1)):
            ids = tri[f]
            ink = color(dz[ids].mean())
            draw.polygon([tuple(a) for a in xy[ids]], fill=ink, outline=ink)
        rows = list(csv.DictReader((job / f"ref{k}" / "regions.csv").open()))
        val = next(
            float(r["rise"])
            for r in rows
            if r["i"] == "120"
            and r["band"] == "chest"
            and r["sector"] == ("front" if sign == 1 else "back")
        )
        text(
            center,
            627,
            ("Грудь" if sign == 1 else "Спина") + f"   +{val:.1f} мм".replace(".", ","),
            23,
            bold=True,
            anchor="mm",
        )
    motion = list(csv.DictReader((job / f"ref{k}" / "motion.csv").open()))
    hem = float(motion[120]["hem"]) - float(motion[30]["hem"])
    text(
        x0,
        683,
        "Подъём низа после усадки    " + f"{hem:.1f} мм".replace(".", ","),
        22,
        "#bacde5",
        anchor="mm",
    )
draw.line([(780 * scale, 156 * scale), (780 * scale, 703 * scale)], fill="#30465a", width=2)
for j in range(1200):
    draw.line(
        [((180 + j) * scale, 749 * scale), ((180 + j) * scale, 771 * scale)],
        fill=color(j / 10),
        width=scale,
    )
for stop in stops:
    text(
        180 + 10 * stop,
        807,
        ("≤ 0" if stop == 0 else "≥ 120 мм" if stop == 120 else str(stop)),
        19,
        anchor="mm",
    )
text(
    780,
    855,
    "Для груди и спины взяты медианы по одним и тем же участкам выкройки. Цвет не измеряет силу натяжения.",
    18,
    "#aac0da",
    anchor="mm",
)
im.resize((1560, 885), Image.Resampling.LANCZOS).save(job / "motion.png")
