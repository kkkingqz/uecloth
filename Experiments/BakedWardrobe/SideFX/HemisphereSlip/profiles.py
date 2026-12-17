"""Diagnostic projections of actual material lines, no spatial amplification."""

import csv
import sys
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from rig import HOLD, SETTLE, STEPS, W

navy = "#142c44"
slate = "#526c83"
skin = "#007d70"
blue = "#185bd6"
red = "#db4718"
paper = "#edf3f8"


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size * 2
    )


def text(x, y, t, size=20, c=navy, align="lm", bold=False):
    d.text((x * 2, y * 2), t, font=font(size, bold), fill=c, anchor=align)


def path(pts, c, w=1):
    d.line([(2 * x, 2 * y) for x, y in pts], fill=c, width=w * 2, joint="curve")


def dot(x, y, r, c):
    d.ellipse(((x - r) * 2, (y - r) * 2, (x + r) * 2, (y + r) * 2), fill=c)


def mm(v):
    return f"{float(v):.1f}".replace(".", ",").replace("-0,0", "0,0")


@lru_cache(None)
def geometry(case):
    r = np.load(case + "/trajectory.npz")
    p = r["positions"] * 1000
    x = p[:, r["surface"]]
    mask = (abs(x[0, :, 0]) < 1e-6) & ((x[0, :, 2] > 0) | (abs(x[0, :, 1]) > 79.9))
    s = x[:, mask, 1:]
    s = s[:, s[0, :, 0].argsort()]
    assert s.shape[1] == 21 and abs(s[0, 10, 0]) < 1e-6
    y = p[:, int(r["nskin"]) + W // 2 :: W, 1:]
    with open(case + "/frames.csv") as f:
        rows = list(csv.DictReader(f))
    return s, y, rows


def panel(left, case, i, label):
    s, y, rows = geometry(case)
    r = rows[i]
    d.rounded_rectangle((left * 2, 252, (left + 506) * 2, 1520), 26, fill="#ffffff")
    text(left + 22, 162, label, 23, bold=True)
    text(left + 483, 162, "Кадр " + str(i), 16, slate, "rm")

    def xy(v):
        return left + 94 + v[1] * 2.53, 447 - v[0] * 2.53

    def curve(v):
        return [xy(a) for a in v]

    def clip(pts):
        out = []
        for (x1, y1), (x2, y2) in pairwise(pts):
            if 191 <= y1 <= 673:
                out.append((x1, y1))
            for v in (673, 191):
                if min(y1, y2) < v < max(y1, y2):
                    out.append((x1 + (x2 - x1) * (v - y1) / (y2 - y1), v))
        if 191 <= y2 <= 673:
            out.append((x2, y2))
        return out

    body = curve(s[i])
    d.polygon([(2 * x, 2 * y) for x, y in body], fill="#c8ece3")
    path(curve(s[SETTLE]), "#8da1b0", 2)
    path(body, skin, 3)
    path([(left + 94, 245), (left + 94, 650)], "#536b81", 10)
    for u in range(left + 98, left + 450, 14):
        path([(u, 447), (u + 7, 447)], "#829aab", 1)
    for x0, y0 in body[1:-1]:
        dot(x0, y0, 2.2, skin)
    band = curve(y[i])
    path(clip(band), blue, 4)
    for x0, y0 in band[::2]:
        if 194 <= y0 <= 670:
            dot(x0, y0, 4, blue)
    a, b = body[10]
    u, v = band[len(band) // 2]
    # The leader lines end at the projected material marks.
    path([(a - 67, b), (a, b)], red, 2)
    direction = 1 if u < left + 392 else -1
    path([(u, v), (u + 52 * direction, v)], blue, 2)
    dot(a, b, 6, red)
    dot(u, v, 5, blue)
    text(a - 72, b, mm(r["delta_apex_y"]), 18, red, "rm", True)
    text(u + 56 * direction, v, mm(r["delta_mark_y"]), 17, blue, "lm" if direction == 1 else "rm", True)
    text(left + 24, 713, "Скольжение", 19, slate)
    value = (mm(r["slip"]) + " мм") if r["slip"] else "—"
    text(left + 477, 713, value, 24, navy, "rm", True)


def figure(cases, frames, labels, title, sub, video):
    global d
    canvas = Image.new("RGB", (3200, 1800), paper)
    d = ImageDraw.Draw(canvas)
    text(30, 45, title, 32, bold=True)
    text(1565, 44, "TRP   /   SF6.2", 23, skin, "rm", True)
    text(32, 94, sub, 20, slate)
    for j, (case, i, label) in enumerate(zip(cases, frames, labels)):
        panel(26 + 521 * j, case, i, label)
    dot(45, 806, 7, red)
    text(62, 806, "Метка кожи", 19)
    dot(256, 806, 7, blue)
    text(273, 806, "Метка ткани", 19)
    text(
        492,
        806,
        "Числа у меток показывают подъём в мм с кадра 36. Серый контур показывает исходную форму.",
        19,
        slate,
    )
    text(
        35,
        854,
        "Скольжение измерено по длине ненатянутой ткани над меткой кожи. После начала отвода ткани измерение отключено.",
        19,
        slate,
    )
    return canvas.resize((1600, 900), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    figure(
        ["yielding"] * 3,
        [36, 60, 96],
        ["После усадки", "Совместное движение", "После скольжения"],
        "Как ткань увлекает поверхность",
        "Одна полусфера радиусом 80 мм    /    Порог сцепления 8    /    Проекция центральных рядов сетки без усиления движения",
        False,
    ).save("profile.png")
    if "--movie" in sys.argv:
        out = Path("movie")
        out.mkdir(exist_ok=True)
        for i in range(SETTLE, STEPS):
            state = (
                "Подъём"
                if i <= 96
                else "Удержание"
                if i <= HOLD
                else "Отвод ткани"
                if i <= 138
                else "Восстановление"
            )
            figure(
                ["yield_none", "flex", "yielding"],
                [i] * 3,
                ["Без трения", "Порог 2", "Порог 8"],
                "Сцепление и скольжение   /   " + state,
                "Одинаковая траектория краёв    /    Материальные ряды через центр полусферы    /    Замедление в 3 раза",
                True,
            ).save(out / f"step-{i - SETTLE:03d}.png", compress_level=2)
    if "--gravity" in sys.argv:
        out = Path("weighted")
        out.mkdir(exist_ok=True)
        figure(
            ["light"] * 3,
            [36, 77, 96],
            ["После усадки", "Пик подъёма", "После срыва"],
            "Оболочка под действием силы тяжести",
            "Порог сцепления 8    /    Плотность оболочки 0,10 кг/м²    /    Ускорение 9,81 м/с²    /    Ход краёв 60 мм",
            False,
        ).save("loaded.png")
        for i in range(SETTLE, STEPS):
            figure(
                ["light_still", "light", "yielding"],
                [i] * 3,
                ["Без тяги", "С тягой", "Без веса, 2 кг/м²"],
                "Подъём и срыв под нагрузкой",
                "Слева и в центре — гравитация и оболочка 0,10 кг/м². Справа — исходный опыт без гравитации. Замедление в 3 раза.",
                True,
            ).save(out / f"step-{i - SETTLE:03d}.png", compress_level=2)
