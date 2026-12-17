"""SF5. Compare common landmarks, penetration, over-limit area and self-contact."""

import csv
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

scale = 2
im = Image.new("RGB", (1500 * scale, 953 * scale), "#0c192a")
draw = ImageDraw.Draw(im)
white = "#ecf3fa"
grey = "#afc5de"
modes = {
    "original": ("#51cce0", "Исходная   ·   1 615"),
    "dense": ("#ffaf63", "Плотная   ·   6 263"),
    "reduced": ("#82de90", "После упрощения   ·   1 615"),
}


def text(x, y, s, size=22, color=white, bold=False, anchor="lm"):
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf"
    draw.text(
        (x * scale, y * scale), s, font=ImageFont.truetype(path, size * scale), fill=color, anchor=anchor
    )


def line(points, color, w=1):
    draw.line(
        [(round(x * scale), round(y * scale)) for x, y in points], color, width=w * scale, joint="curve"
    )


def read(path):
    with open(path) as fp:
        return list(csv.DictReader(fp))


frames = {m: read(Path(m) / "frames.csv")[30:] for m in modes}
text(55, 54, "Как плотность сетки влияет на посадку футболки", 36, bold=True)
text(1442, 54, "TRP   /   SF5", 23, "#6adecf", True, "rm")
text(
    55,
    106,
    "Anny S    ·    Tee-A01    ·    Подъём и возврат обеих рук    ·    181 кадр при 60 Гц",
    23,
    grey,
)
for x, (color, title) in zip([55, 450, 850], modes.values()):
    line([(x, 163), (x + 45, 163)], color, 5)
    text(x + 60, 163, title, 23)


def chart(left, top, title, key, step):
    text(left, top, title, 23, bold=True)
    x0, y0 = left + 70, top + 55
    w, h = 568, 188
    data = {}
    for m in modes:
        if key == "hem_mm" and m == "reduced":
            continue
        v = [float(r[key]) for r in frames[m]]
        data[m] = [a - v[0] for a in v] if key == "hem_mm" else v
    step = max(
        step, math.ceil((max(map(max, data.values())) - min(0, min(map(min, data.values())))) / 6)
    )
    lo = min(0, math.floor(min(map(min, data.values())) / step)) * step
    hi = max(1, math.ceil(max(map(max, data.values())) / step)) * step

    def y(v):
        return y0 + h * (hi - v) / (hi - lo)

    for value in range(lo, hi + 1, step):
        line([(x0, y(value)), (x0 + w, y(value))], "#47647a" if value == 0 else "#24384c")
        text(x0 - 15, y(value), str(value), 19, grey, anchor="rm")
    for i, s in enumerate(("Стойка", "Руки вверху", "Возврат")):
        x = x0 + i * w / 2
        line([(x, y0), (x, y0 + h)], "#354960")
        text(x, y0 + h + 28, s, 19, grey, anchor=("lm", "mm", "rm")[i])
    for m, v in data.items():
        line([(x0 + i * w / 180, y(a)) for i, a in enumerate(v)], modes[m][0], 3)


chart(55, 228, "Подъём низа после усадки, мм", "hem_mm", 2)
chart(795, 228, "Глубина пересечения с телом, мм", "sampled_mm", 3)
text(55, 570, "Площадь сверх пределов при 113°, %", 23, bold=True)
regions = read("regions.csv")
for j, (reg, title) in enumerate([("all", "Вся футболка"), ("armhole", "У пройм")]):
    x = 55 + j * 350
    text(x, 620, title, 21, grey)
    for i, (name, (color, _)) in enumerate(modes.items()):
        ratio = float(
            next(
                r["over_area_pct"]
                for r in regions
                if r["case"] == name and r["phase"] == "90" and r["region"] == reg
            )
        )
        line([(x, 674 + 55 * i), (x + 211, 674 + 55 * i)], "#24384c", 17)
        line([(x, 674 + 55 * i), (x + 211 * ratio / 100, 674 + 55 * i)], color, 17)
        text(x + 299, 674 + 55 * i, f"{ratio:.1f} %".replace(".", ","), 19, color, anchor="rm")
text(795, 570, "Кадры с дефектами, из 181", 23, bold=True)
for j, (key, title) in enumerate([("hits", "Проколы тела"), ("folds", "Самопересечения ткани")]):
    y = 611 + 134 * j
    text(795, y, title, 20, grey)
    for i, (name, (color, _)) in enumerate(modes.items()):
        yy = y + 32 + 26 * i
        flags = [float(r[key]) > 0 for r in frames[name]]
        line([(795, yy), (1368, yy)], "#24384c", 10)
        for k, flag in enumerate(flags):
            if flag:
                left = 795 + 573 * k / 181
                line([(left, yy), (left + 3.2, yy)], color, 10)
        text(1434, yy, str(sum(flags)), 19, color, anchor="rm")
text(
    55,
    910,
    "После упрощения точки нижнего края сохраняют свои координаты, поэтому две кривые подъёма совпадают.",
    21,
    grey,
)
im.resize((1500, 953), Image.Resampling.LANCZOS).save("resolution.png")
