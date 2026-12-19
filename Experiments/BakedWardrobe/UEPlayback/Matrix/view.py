"""Bundle matched Vulkan shots and CSV summaries without modifying the captures."""

import base64, csv, json, sys
from pathlib import Path

shots = [
    ("settled", "Стойка", "stand", 60),
    ("walk", "Шаг", "walk", 60),
    ("arms", "Руки вверх", "arms_up", 90),
    ("bend", "Наклон", "bend_arms", 90),
    ("seat", "Посадка", "sit", 84),
    ("squat", "Присед", "squat", 90),
    ("fold", "Быстрый присед", "rapid_squats", 105),
    ("spin", "Разворот", "reversals", 111),
]


def bundle(root, dest):
    titles = {
        key: data["title"]
        for key, data in json.loads(
            (Path(__file__).resolve().parents[1] / "Wardrobe/items.json").read_text()
        ).items()
    }
    data = {}
    with (root / "results.csv").open() as stream:
        for row in csv.DictReader(stream):
            key = row["body"] + row["item"]
            data.setdefault(key, {"kind": row["variant"], "clips": {}})["clips"][row["clip"]] = row
    assert len(data) == 15 and all(len(r["clips"]) == 13 for r in data.values())
    for key, r in data.items():
        for mode in ["ref"] if r["kind"] in ("recording", "lost") else ["ref", "blend"]:
            folder = root / "Vulkan" / (key[0] + "_" + key[1:] + "_" + mode)
            log = folder.with_suffix(".log").read_text()
            assert "TRP_SURFACE_CAPTURED" in log and "api=Vulkan" in log
            assert "TRP_SURFACE_READY Anny " + key[0] + " " + key[1:] + " " in log
            r[mode] = []
            for name, *_ in shots:
                png = (folder / (name + ".png")).read_bytes()
                assert png.startswith(b"\x89PNG") and int.from_bytes(png[16:20], "big") == 1280
                r[mode].append("data:image/png;base64," + base64.b64encode(png).decode("ascii"))
    template = Path(__file__).with_name("view.html").read_text()
    dest.write_text(
        template.replace(
            "MATRIX_DATA", json.dumps([shots, titles, data], ensure_ascii=False, separators=(",", ":"))
        )
    )


if __name__ == "__main__":
    bundle(*map(Path, sys.argv[1:]))
