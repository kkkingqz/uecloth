"""Compare matched trials at the same frame with and without the garment."""

import csv
import math

from PIL import Image, ImageDraw, ImageFont

image = Image.new("RGB", (3200, 1920), "#0b1727")
draw = ImageDraw.Draw(image)


def text(x, y, msg, size=19, col="#ebf4ff", anchor="lm", bold=False):
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf"
    draw.text((2 * x, 2 * y), msg, font=ImageFont.truetype(font, size * 2), fill=col, anchor=anchor)


def line(points, c="#294057", w=1):
    draw.line([(2 * x, 2 * y) for x, y in points], fill=c, width=2 * w, joint="curve")


with open("paired.csv") as fp:
    rows = list(csv.DictReader(fp))

cases = [
    ("top_firm_heavy", "Верхний край  ·  0,30", "#a3b9dd"),
    ("top_firm_mass_grip", "Верхний край  ·  0,95", "#f3bd69"),
    ("sling_firm_mass_floating", "Опора снизу  ·  0,30", "#37dfc1"),
    ("sling_firm_mass_grip", "Опора снизу  ·  0,95", "#ea93c2"),
]


def plot(left, top, title, key, step):
    text(left, top, title, 23, bold=True)
    x0, y0, w, h = left + 70, top + 46, 620, 215
    sets = [
        [float(r[key]) for r in rows if r["case"] == case and r["base"] == "bare_heavy"]
        for case, _, _ in cases
    ]
    assert all(len(v) == 133 for v in sets)
    lo = min(0, math.floor(min(map(min, sets)) / step))
    hi = max(1, math.ceil(max(map(max, sets)) / step))

    def sx(a):
        return x0 + w * a / 132

    def sy(b):
        return y0 + h * (hi - b / step) / (hi - lo)

    for a, b in [(30, 58), (76, 104)]:
        draw.rectangle((sx(a) * 2, y0 * 2, sx(b) * 2, (y0 + h) * 2), fill="#193449")
    for v in range(lo, hi + 1, max(1, math.ceil((hi - lo) / 6))):
        line([(x0, sy(v * step)), (x0 + w, sy(v * step))], "#708397" if v == 0 else "#294057")
        text(x0 - 14, sy(v * step), f"{v * step:g}".replace(".", ","), 17, "#c1d1df", "rm")
    for f in [0, 30, 58, 76, 104, 132]:
        line([(sx(f), y0), (sx(f), y0 + h)])
        text(sx(f), y0 + h + 21, str(f), 17, "#c1d1df", "mm")
    for (_, _, color), values in zip(cases, sets):
        line([(sx(i), sy(v)) for i, v in enumerate(values)], color, 3)


text(52, 52, "Как бандо смещает мягкую поверхность", 38, bold=True)
text(1540, 52, "TRP   /   SF6.1", 24, "#7fe4d3", "rm", True)
text(
    52,
    110,
    "Anny S    ·    Изменение относительно той же позы без одежды    ·    Одна выкройка    ·    60 кадров/с",
    23,
    "#aec6dd",
)
for x, (_, label, color) in zip([52, 445, 845, 1215], cases):
    line([(x, 164), (x + 36, 164)], color, 5)
    text(x + 46, 164, label, 21)
plot(52, 223, "Смещение кожи вверх, мм", "skin_z", 1)
plot(832, 223, "Боковое смещение кожи, мм", "skin_x", 0.5)
plot(52, 554, "Смещение центра объёма вверх, мм", "centroid_z", 0.2)
plot(832, 554, "Максимальное вдавливание, мм", "inward", 2)
text(
    52,
    876,
    "По горизонтали указаны кадры. Выделены подъём на 22 мм и боковое движение на 20 мм с удержанием.",
    20,
)
text(
    52,
    915,
    "В легенде указаны настройки трения Vellum. Среднее по 170 точкам кожи и центр объёма всей оболочки измерены отдельно.",
    19,
    "#b8cce3",
)
image.resize((1600, 960), Image.Resampling.LANCZOS).save("response.png")
