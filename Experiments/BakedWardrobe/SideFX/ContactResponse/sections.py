"""True plane sections through the visible surfaces, including overhangs."""

from pathlib import Path

import numpy as np


def strokes(points, triangles, x_origin):
    t = points[triangles].astype(float) * 1000
    t = t[(t[:, :, 0].min(1) <= 90) & (t[:, :, 0].max(1) > 90) & (t[:, :, 1].max(1) < -70)]
    start = t
    end = np.roll(t, 1, axis=1)
    crosses = (start[:, :, 0] <= 90) != (end[:, :, 0] <= 90)
    a, b = start[crosses], end[crosses]
    s = a + (b - a) * ((90 - a[:, 0]) / (b[:, 0] - a[:, 0]))[:, None]
    q = np.column_stack([x_origin + (-s[:, 1] - 115) * 2.25, 139 + (350 - s[:, 2]) * 2.25])
    return " ".join(f"M{x0:.2f},{y0:.2f}L{x1:.2f},{y1:.2f}" for x0, y0, x1, y1 in q.reshape(-1, 4))


def diagram():
    nodes = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="652" viewBox="0 0 1020 652">',
        '<rect width="1020" height="652" fill="#f8f9fb"/>',
        '<g font-family="DejaVu Sans,sans-serif" fill="#182c3e">',
    ]

    def label(x, y, size, title):
        nodes.append(f'<text x="{x}" y="{y}" font-size="{size}">{title}</text>')

    label(34, 40, 24, "Anny S   /   Вертикальное сечение под полосой")
    label(
        34,
        71,
        15,
        "90 мм от средней линии тела     ·     Вид сбоку     ·     Передняя поверхность справа",
    )
    with np.load("strip_fast/trajectory.npz") as data:
        outer = data["faces"]
    colors = ["#788695", "#006d70", "#cb4217"]
    for k, (name, caption) in enumerate(
        [("strip_fast", "Общая полость"), ("rim", "Фиксация границы"), ("split", "Три полости")]
    ):
        x = 32 + 328 * k
        nodes.append(f'<clipPath id="p{k}"><rect x="{x}" y="139" width="301" height="450"/></clipPath>')
        label(x + 12, 122, 19, caption)
        nodes.append(
            f'<g clip-path="url(#p{k})"><rect x="{x}" y="139" width="301" height="450" fill="white"/>'
        )
        for j in range(11):
            y = 139 + j * 45
            nodes.append(f'<path d="M{x},{y}h301" stroke="#e8ebee"/>')
        with np.load(name + "/trajectory.npz") as data, np.load(name + "/garment.npz") as cloth:
            track = data["x"]
            curves = [
                strokes(track[168], outer, x + 30),
                strokes(track[102], outer, x + 30),
                strokes(track[102], cloth["f"] + int(cloth["n"]), x + 30),
            ]
        for curve, color, width in zip(curves, colors, [4.0, 2.4, 2.8]):
            nodes.append(
                f'<path d="{curve}" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>'
            )
        nodes.append("</g>")
    for x, color, title in zip(
        [34, 310, 519], colors, ["После снятия нагрузки", "Под нагрузкой", "Ткань"]
    ):
        nodes.append(f'<path d="M{x},620h27" stroke="{color}" stroke-width="4"/>')
        label(x + 38, 625, 16, title)
    nodes.append('<path d="M808,615v10m0,-5h45m0,-5v10" stroke="#182c3e" stroke-width="2"/>')
    label(867, 625, 16, "20 мм")
    nodes.append("</g></svg>")
    Path("sections.svg").write_text("\n".join(nodes) + "\n")


if __name__ == "__main__":
    diagram()
