"""SF4.2. Plot the full active cycle, with contact depth measured against the rendered surface."""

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
    "hard": ("#b9c6da", "Жёсткий участок"),
    "soft": ("#ffaf63", "Мягкая оболочка"),
    "volume": ("#54dfd0", "Оболочка с сохранением объёма"),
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
response = read("response.csv")
text(55, 54, "Взаимодействие футболки и мягкой поверхности", 36, bold=True)
text(1442, 54, "TRP   /   SF4.2", 23, "#6adecf", True, "rm")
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


def chart(left, top, title, key, step, source=False):
    text(left, top, title, 23, bold=True)
    x0, y0 = left + 70, top + 55
    w, h = 568, 188
    data = {}
    for m in modes:
        if source and m == "hard":
            continue
        rows = [r for r in response if r["mode"] == m][30:] if source else frames[m]
        v = [float(r[key]) for r in rows]
        data[m] = [a - v[0] for a in v] if key == "hem_mm" else v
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
chart(795, 228, "Глубина пересечения с телом, мм", "depth_mm", 3)
for mode, (color, _) in modes.items():
    v = frames[mode]
    if any(float(row["folds"]) for row in v):
        for i, row in enumerate(v):
            if float(row["folds"]):
                x = 865 + i * 568 / 180
                line([(x, 486), (x + 3, 486)], color, 5)
        text(1265, 455, "Самопересечения ткани", 19, color, anchor="rm")
chart(55, 568, "Вклад футболки в изменение объёма, мл", "net_ml", 40, True)
chart(795, 568, "Смещение поверхности наружу, мл", "out_ml", 10, True)
text(
    55,
    913,
    "Нижние графики показывают разницу между движением с футболкой и тем же движением без неё.",
    22,
    grey,
)
im.resize((1500, 953), Image.Resampling.LANCZOS).save("comparison.png")
