"""Orthographic cross sections of the computed meshes at a fixed world plane."""

import csv
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from pad import SETTLE
from PIL import Image, ImageDraw, ImageFont

navy = "#102942"
green = "#007566"
blue = "#2159cf"
grey = "#566a7f"
orange = "#ce4010"


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size
    )


def text(x, y, txt, size=20, color=navy, bold=False, anchor="lm"):
    d.text((x, y), txt, font=font(size, bold), anchor=anchor, fill=color)


def fmt(v):
    return f"{float(v):.1f}".replace(".", ",").replace("-0,0", "0,0")


@lru_cache(None)
def data(case):
    with open(case + "/frames.csv") as f:
        rows = list(csv.DictReader(f))
    marks = np.load(case + "/trajectory.npz")["positions"] * 1000
    return (
        np.load(case + "/sections.npz")["profiles"],
        rows,
        marks[:, [312, 626 + (marks.shape[1] - 626) // 2]],
    )


def panel(x, case, label, i, moving):
    profiles, rows, marks = data(case)
    r = rows[i]
    across = case.startswith("front") and not moving
    offset = 2 if across else 0
    d.rounded_rectangle((x, 128, x + 496, 808), radius=18, fill="white")
    text(x + 23, 161, label, 24, navy, True)
    text(
        x + 23, 195, "Поперёк, правый бок сверху" if across else "Вертикальный срез по центру", 18, grey
    )

    def xy(z, t):
        return x + 128 + z * 1.83, 456 - t * 1.83

    for t in range(-120, 121, 40):
        d.line([xy(0, t), xy(140, t)], "#dfe8ef", 2)
        text(x + 103, 454 - t * 1.83, str(t), 16, grey, anchor="rm")

    def line(z):
        return [xy(v, t) for v, t in zip(z, range(-120, 121, 2)) if np.isfinite(v)]

    surface = line(profiles[i, offset])
    d.polygon([xy(0, -120), *surface, xy(0, 120)], fill="#c6ede4")
    d.line([xy(0, -120), xy(0, 120)], navy, 6)
    for j in range(0, 120, 4):
        d.line(line(profiles[SETTLE, offset])[j : j + 3], grey, 2)
    d.line(surface, green, 4, joint="curve")
    d.line(line(profiles[i, offset + 1]), blue, 5, joint="curve")
    if moving:
        for (xx, y, z), color in zip(marks[i], (orange, blue)):
            u, v = xy(z, y)
            d.ellipse((u - 7, v - 7, u + 7, v + 7), fill=color, outline="white", width=2)
        text(x + 23, 725, "Подъём кожи    " + fmt(r["lift"]) + " мм", 22, green, True)
        text(x + 23, 766, "Скольжение    " + fmt(r["slip"]) + " мм", 21, blue)
    else:
        text(x + 23, 725, "Вдавливание    " + fmt(r["mm_in"]) + " мм", 22, green, True)
        delta = 100 * float(r["ml_delta"]) / float(rows[SETTLE]["ml"])
        text(x + 23, 766, "Изменение объёма    " + fmt(delta) + " %", 21, navy)


def figure(cases, labels, frames, moving=False, title=None, foot=None):
    global d
    im = Image.new("RGB", (1600, 900), "#edf3f8")
    d = ImageDraw.Draw(im)
    i = frames[0]
    text(
        38,
        45,
        title or ("Ход краёв полотна на 60 мм" if moving else "Перераспределение мягких тканей"),
        34,
        navy,
        True,
    )
    if not title:
        phase = (
            ("Тяга" if i <= 246 else "Удержание")
            if moving
            else (
                "Усадка"
                if i <= 42
                else "Сжатие"
                if i <= 126
                else "Удержание"
                if i <= 186
                else "Разгрузка"
            )
        )
        text(1560, 45, f"{phase}   /   {i}   /   {fmt(i / 60)} с", 23, grey, True, "rm")
    for x, c, k in [
        (40, green, "Поверхность"),
        (335, blue, "Полотно"),
        (577, grey, "После усадки под весом"),
    ]:
        d.line((x, 92, x + 37, 92), c, 5)
        text(x + 51, 92, k, 20, c, True)
    text(1560, 92, "Одинаковый масштаб   /   мм", 19, grey, anchor="rm")
    for x, case, label, k in zip([38, 552, 1066], cases, labels, frames):
        panel(x, case, label, k, moving)
    text(
        40,
        852,
        foot
        or (
            "Точки отмечают одни и те же вершины кожи и полотна. Подъём и скольжение отсчитаны от начала тяги."
            if moving
            else "Гравитация действует постоянно. Движутся только крепления ткани. Вдавливание измерено в центре после усадки."
        ),
        20,
        grey,
    )
    return im


def curves(case, steps):
    global d
    im = Image.new("RGB", (1600, 900), "#edf3f8")
    d = ImageDraw.Draw(im)
    text(45, 52, f"Когда полотно начинает скользить    /    Подшагов за кадр {steps}", 36, navy, True)
    text(
        45, 106, "Края проходят 60 мм за секунду. Затем полотно остаётся натянутым ещё 0,3 с.", 24, grey
    )
    rows = data(case)[1][186:265]

    def xy(j, v):
        return 120 + j * 18, 739 - v * 8.5

    d.rectangle([xy(0, 60), xy(60, 0)], fill="white")
    d.rectangle([xy(60, 60), xy(78, 0)], fill="#d7e3ec")
    for k in range(7):
        u, v = xy(0, 10 * k)
        text(u - 20, v, f"{10 * k}", 20, grey, anchor="rm")
        d.line([(u, v), xy(78, 10 * k)], "#cfdae4", 2)
    for j in [0, 12, 24, 36, 48, 60, 72, 78]:
        u, v = xy(j, 0)
        text(u, v + 26, fmt(j / 60), 20, grey, anchor="mm")
    text(78, 190, "мм", 21, grey, True, anchor="mm")
    text(1550, 765, "с", 22, grey, True)
    for left, key, label, c in [
        (128, "travel", "Метка полотна", blue),
        (487, "lift", "Метка кожи", green),
        (806, "bulk", "Центр объёма", navy),
        (1170, "slip", "Скольжение", orange),
    ]:
        d.line((left, 175, left + 38, 175), c, 5)
        text(left + 52, 175, label, 22, c, True)
        pts = [xy(j, float(r[key])) for j, r in enumerate(rows)]
        d.line(pts, c, 5, joint="curve")
        u, v = pts[60]
        d.ellipse((u - 7, v - 7, u + 7, v + 7), fill=c, outline="white", width=2)
        text(u + 22, v - 22, fmt(rows[60][key]) + " мм", 22, c, True)
    text(
        50,
        842,
        "Скольжение измерено по ненатянутой выкройке. Остальные смещения измерены по вертикали.",
        22,
        grey,
    )
    im.save(f"traction-{steps}.png")


if __name__ == "__main__":
    static = ["belt_round", sys.argv[1], "front_round"]
    moving = ["front_round_long_slick_moving", sys.argv[2], "front_round_long_grip_moving"]
    names = ["Узкая полоса", "Сплошное покрытие  ·  3%", "Свободные бока"]
    thresholds = ["Без трения", "Порог 2  ·  динамика 0,9", "Порог 8  ·  динамика 0,1"]
    figure(static, names, [186] * 3).save("compression.png")
    for case, name in zip(static, names):
        figure(
            [case] * 3, ["После усадки", "Частичное сжатие", "Полное сжатие"], [42, 84, 186], title=name
        ).save(case + ".png")
    curves(moving[1], 3)
    fine = moving[1] + "_fine"
    curves(fine, 6)
    figure(
        [fine] * 3,
        ["Начало тяги", "Сцепление", "Скольжение"],
        [186, 210, 246],
        True,
        title="Выраженный подъём при шести подшагах",
    ).save("strong.png")
    figure(moving, thresholds, [246] * 3, True).save("motion.png")
    if "--movie" in sys.argv:
        for key, cases, labels, indices in [
            ("compression", static, names, range(0, 253, 2)),
            ("motion", moving, thresholds, range(186, 265)),
        ]:
            Path(key).mkdir()
            for j, i in enumerate(indices):
                figure(cases, labels, [i] * 3, key == "motion").save(
                    f"{key}/step-{j:03}.png", compress_level=1
                )
