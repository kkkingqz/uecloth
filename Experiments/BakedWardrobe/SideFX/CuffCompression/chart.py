"""Diagnostic profiles and the time course of measured deformation."""

import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def load(path):
    with Path(path).open() as f:
        return list(csv.DictReader(f))


profiles = load("rings.csv")
frames = load("timeline.csv")
cases = [
    ("volume_driven", "Vellum Soft Body", "#b0c5e3"),
    ("pressure_driven", "Pressure", "#42d4bb"),
    ("pressure_local", "Pressure локально", "#ffaf52"),
    ("otis_inward", "Otis внутрь", "#cd93fa"),
]
im = Image.new("RGB", (3040, 1980), "#0c192a")
draw = ImageDraw.Draw(im)


def text(x, y, s, size=21, c="#e8f2fc", anchor="lm", bold=False):
    name = "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf"
    draw.text((x * 2, y * 2), s, fill=c, font=ImageFont.truetype(name, size * 2), anchor=anchor)


def line(points, color="#304861", width=1):
    draw.line([(int(2 * x), int(2 * y)) for x, y in points], fill=color, width=width * 2, joint="curve")


def plot(left, top, title, key, yticks):
    text(left, top, title, 23, bold=True)
    x0, y0, w, h = left + 61, top + 52, 604, 214
    axial = key == "dr_mm"

    def sx(a):
        return x0 + w * ((a + 80) / 160 if axial else a / 105)

    def sy(v):
        return y0 + h * (yticks[-1] - v) / (yticks[-1] - yticks[0])

    if axial:
        draw.rectangle((sx(-16) * 2, y0 * 2, sx(16) * 2, (y0 + h) * 2), fill="#27313c")
    for v in yticks:
        line([(x0, sy(v)), (x0 + w, sy(v))], "#647687" if v == 0 else "#293f54")
        text(x0 - 12, sy(v), str(v), 18, "#c1d1df", "rm")
    ticks = [-80, -48, -16, 16, 48, 80] if axial else [0, 24, 44, 60, 84, 105]
    for a in ticks:
        line([(sx(a), y0), (sx(a), y0 + h)])
        text(sx(a), y0 + h + 24, str(a), 18, "#c1d1df", "mm")
    for case, _, color in cases:
        data = profiles if axial else frames
        points = [
            (sx(float(r["material_mm" if axial else "index"])), sy(float(r[key])))
            for r in data
            if r["case"] == case and (not axial or r["index"] == "44")
        ]
        line(points, color, 3)


text(52, 54, "Куда смещается поверхность под манжетой", 39, bold=True)
text(1460, 54, "TRP   /   SF6", 24, "#7fe4d3", "rm", True)
text(
    52,
    108,
    "Манжета шириной 32 мм    ·    Цилиндр Ø 90 мм    ·    Жёсткое ядро Ø 50 мм    ·    60 кадров/с",
    23,
    "#b4cbe1",
)
for x, (_, name, c) in zip([52, 425, 762, 1178], cases):
    line([(x, 167), (x + 40, 167)], c, 5)
    text(x + 54, 167, name, 22)
plot(52, 228, "Изменение радиуса вдоль цилиндра, мм", "dr_mm", [-12, -8, -4, 0, 4, 8])
plot(792, 228, "Изменение объёма мягкого слоя, %", "change_pct", [-16, -12, -8, -4, 0, 4])
plot(52, 576, "Вдавливание в центре, мм", "depth_mm", [-2, 0, 2, 4, 6, 8, 10])
plot(792, 576, "Наибольший выступ кольца, мм", "bulge_mm", [0, 1, 2, 3, 4, 5, 6])
text(
    52,
    920,
    "Слева вверху показан профиль на кадре 44. По горизонтали отложена исходная высота в мм, тёмная полоса — манжета.",
    20,
)
text(
    52,
    956,
    "На остальных графиках по горизонтали указаны кадры. Обжатие до кадра 24, удержание до 44, снятие нагрузки к 60.",
    20,
)
im.resize((1520, 990), Image.Resampling.LANCZOS).save("compression.png")
