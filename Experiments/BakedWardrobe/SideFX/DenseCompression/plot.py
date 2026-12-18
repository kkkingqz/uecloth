"""Plot measured front-surface profiles from the recorded sections, no interpolation across gaps."""

import csv
from pathlib import Path

names = {
    "strip": "Узкая полоса",
    "broad": "Широкое полотно",
    "front": "Односторонний прижим",
    "single": "Только локальная камера",
    "belt": "Замкнутый пояс 810 мм",
    "fitted": "Пояс 810 мм со стартом у тела",
    "tight": "Замкнутый пояс 705 мм",
}


def line(x, y, a, b, color, dash=""):
    return f'<path d="M{x} {y} L{a} {b}" stroke="{color}" stroke-dasharray="{dash or "none"}"/>'


def label(x, y, text, size=15, anchor="start", bold=400):
    return f'<text x="{x}" y="{y}" font-weight="{bold}" font-size="{size}" text-anchor="{anchor}">{text}</text>'


def chart(rows):
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1396" width="1200" height="1396" font-family="DejaVu Sans, sans-serif" fill="#162e42">',
        '<rect width="1200" height="1396" fill="#f3f6f9"/>',
        label(40, 44, "Anny S   /   Сжатие поверхности в Vellum", 26, bold=700),
        label(
            40,
            76,
            "По вертикали — выступание вперёд в мм. По горизонтали — смещение от центра сечения в мм.",
        ),
    ]
    colors = {"free_mm": "#6b7785", "skin_mm": "#007b78", "cloth_mm": "#c65014"}
    for i, (key, text) in enumerate(zip(colors, ["Без нагрузки", "Под нагрузкой", "Ткань"])):
        pos = 40 + i * 230
        lines.extend(
            [
                line(pos, 105, pos + 36, 105, colors[key], "6 4" if i == 0 else ""),
                label(pos + 46, 110, text),
            ]
        )
    for i, row in enumerate(rows):
        name = row["run"]
        case = name.split("_")[0]
        x, y = 32 + 578 * (i % 2), 130 + 306 * (i // 2)
        side = case == "front"
        axis = "x" if side else "z"
        lines.extend(
            [
                f'<g transform="translate({x} {y})">',
                '<rect width="556" height="288" rx="10" fill="white"/>',
                label(20, 33, names[case], 18, bold=700),
                label(532, 33, "поперёк" if side else "снизу вверх", 14, "end"),
            ]
        )
        limit = 60 if side else 80
        for tick in range(120, 201, 20):
            j = 54 + (200 - tick) * 2
            lines.extend([line(58, j, 536, j, "#dce4ec"), label(46, j + 5, str(tick), 14, "end")])
        for step in range(-2, 3):
            j = 297 + 119.5 * step
            lines.extend(
                [line(j, 54, j, 234, "#dce4ec"), label(j, 260, str(step * limit // 2), 14, "middle")]
            )
        with (Path(name) / "profiles.csv").open() as fp:
            data = {
                int(r["offset_mm"]): r
                for r in csv.DictReader(fp)
                if r["axis"] == axis and r["frame"] == row["frame"]
            }
        for key, color in colors.items():
            pen = "M"
            path = []
            for at in range(-limit, limit + 1, 2):
                number = data.get(at, {}).get(key)
                if not number or not 110 <= float(number) <= 200:
                    pen = "M"
                    continue
                path.append(f"{pen}{297 + 239 * at / limit:.1f} {54 + (200 - float(number)) * 2:.1f}")
                pen = "L"
            dash = ' stroke-dasharray="6 4"' if key == "free_mm" else ""
            lines.append(
                f'<path d="{" ".join(path)}" stroke="{color}" stroke-width="2.3" fill="none"{dash}/>'
            )
        lines.append("</g>")
    if len(rows) == 7:
        lines.append(
            '<g transform="translate(610 1048)"><rect width="556" height="288" rx="10" fill="white"/>'
        )
        lines.append(label(20, 32, "Смещение пояса спереди, мм", 18, bold=700))
        paths = []
        for i, (name, title, color) in enumerate(
            [
                ("belt", "810 мм", "#16487b"),
                ("tight", "705 мм", "#a44f1d"),
                ("fitted", "810 мм у тела", "#00826a"),
            ]
        ):
            with open(name + "_fast/belt.csv") as fp:
                paths.append(([float(r["front_mm"]) for r in csv.DictReader(fp)], color))
            lines.append(f'<text x="{58 + 150 * i}" y="58" font-size="15" fill="{color}">{title}</text>')
        high = int(max(max(p) for p, _ in paths) // 10 + 1) * 10
        low = int(min(min(p) for p, _ in paths) // 10) * 10
        for j in range(low, high + 1, 10):
            yy = 75 + 148 * (high - j) / (high - low)
            lines.extend([line(58, yy, 536, yy, "#dce4ec"), label(46, yy + 5, str(j), 14, "end")])
        for tick in range(5):
            lines.append(
                label(58 + 119.5 * tick, 259, f"{tick * 0.7:.1f} с".replace(".", ","), 14, "middle")
            )
        for values, color in paths:
            curve = " ".join(
                f"{58 + 478 * k / (len(values) - 1):.1f},{75 + 148 * (high - v) / (high - low):.1f}"
                for k, v in enumerate(values)
            )
            lines.append(f'<polyline points="{curve}" stroke="{color}" stroke-width="2.4" fill="none"/>')
        lines.append("</g>")
    lines.extend(
        [
            label(
                40,
                1378,
                "Скачок контура у складки может отражать смену видимой поверхности. Выпирание измерено отдельно по треугольникам.",
                14,
            ),
            "</svg>",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    with open("overview.csv") as fp:
        # Exclude the double-pressure variant, which changes the free body volume.
        rows = [row for row in csv.DictReader(fp) if row["run"] != "cap_fast"]
        Path("profiles.svg").write_text(chart(rows))
