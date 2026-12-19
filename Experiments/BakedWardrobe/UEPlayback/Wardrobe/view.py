"""Offline comparison of the original, row-based and contact-based releases in UE."""

import base64, csv, json, sys
from pathlib import Path
from measure import items

root, dest = map(Path, sys.argv[1:])
shots = [
    ("settled", "Стойка", "stand", 60),
    ("walk", "Шаг", "walk", 60),
    ("arms", "Руки вверх", "arms_up", 90),
    ("bend", "Наклон", "bend_arms", 90),
    ("seat", "Посадка", "sit", 84),
    ("squat", "Присед", "squat", 90),
    ("fast", "Быстрый присед", "rapid_squats", 33),
    ("fold", "Складка", "rapid_squats", 105),
    ("spin", "Разворот", "reversals", 111),
    ("grid_squat", "Сетка UV", "squat", 90),
]


def image(folder, key):
    png = (folder / (key + ".png")).read_bytes()
    assert png.startswith(b"\x89PNG") and int.from_bytes(png[16:20], "big") == 1280
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


with (root / "results.csv").open() as stream:
    stats = {(r["item"], r["variant"], r["clip"]): r for r in csv.DictReader(stream)}
page = Path(__file__).with_name("view.html").read_text()
data = {}
for code, item in items.items():
    modes = {"ref": root / ("ref_" + code)}
    if (code, "line", "stand") in stats:
        modes["line"] = root / ("blend_" + code)
    if (code, "contact", "stand") in stats:
        modes["contact"] = root / "contact" / ("blend_" + code)
    data[code] = dict(
        title=item["title"],
        images={mode: [image(folder, s[0]) for s in shots] for mode, folder in modes.items()},
    )


def js(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


dest.write_text(
    page.replace("SHOTS_JSON", js(shots))
    .replace("RESULTS_JSON", js(list(stats.values())))
    .replace("IMAGES_JSON", js(data))
)
