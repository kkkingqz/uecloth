"""Measured signed response, from stopping to the start of ascent."""

from PIL import Image, ImageDraw
from report import read
from view import BLUE, DIM, GOLD, INK, MINT, face

im = Image.new("RGB", (1500, 920), "#0c1522")
d = ImageDraw.Draw(im)


def text(x, y, s, size=22, color=INK, bold=False, anchor="lm"):
    d.text((x, y), s, fill=color, font=face(size, bold), anchor=anchor)


text(85, 66, "Что происходит после остановки в приседе", 42, bold=True)
text(
    87,
    123,
    "Anny S   /   Грудная область слева   /   Ось вверх относительно корпуса   /   Спуск за 0,30 с",
    24,
    DIM,
)
text(87, 165, "Смещение, мм", 20, DIM)


def point(t, val):
    return (145 + t * 1.8, 548 - val * 1.74)


for tick in range(-100, 201, 50):
    x, y = point(0, tick)
    d.line((x, y, 1405, y), DIM if not tick else "#2b3f58", 2)
    text(x - 23, y, str(tick), 20, anchor="rm")
for tick in range(0, 701, 100):
    x, y = point(tick, 200)
    d.line((x, y, x, 722), "#2b3f58", 1)
    text(x, 752, str(tick), 20, anchor="mm")
text(1405, 792, "Время с остановки, мс", 20, DIM, anchor="rm")
colors = [MINT, GOLD, BLUE]
for k, (name, label, pos) in enumerate(
    [
        ("active", "Без передачи скорости", 350),
        ("follow", "С передачей скорости", 740),
        ("carry", "С движущимися опорами", 1120),
    ]
):
    q = read("series_" + name)["local"][:, 0, 2]
    u = q[575:618] - q[612:618].mean()
    pts = [point(i * 1000 / 60, x) for i, x in enumerate(u)]
    d.line(pts, colors[k], 4, joint="curve")
    for p in pts[::3]:
        d.circle(p, 4, colors[k])
    d.line((pos, 165, pos + 30, 165), colors[k], 5)
    text(pos + 43, 165, label, 18, colors[k])
    if k == 0:
        i = int(u.argmin())
        x, y = pts[i]
        text(x, y + 28, f"{u[i]:.1f} мм".replace(".", ","), 21, MINT, True, "mm")
text(
    85,
    842,
    "Ноль — среднее положение в конце удержания. Отмечен каждый третий кадр из расчёта при 60 Гц.",
    20,
    DIM,
)
text(
    85,
    880,
    "В быстром приседе есть пересечения кожи. График показывает реакцию решателя, величины нельзя считать эталоном.",
    20,
    DIM,
)
im.save("SF7_Squat_Response.png")
