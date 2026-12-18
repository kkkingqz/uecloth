"""Measured samples only. A horizontal section for translation and yaw."""

import csv
import json
import sys
from pathlib import Path

from analysis import read
from drives import gains, here, motion

sys.path.insert(0, str(here.parent))
from ChestControl.preview import pack

titles = {
    "base": "Без усиления",
    "chest": "Грудь",
    "body": "Корпус и таз",
    "all": "Всё тело",
    "custom": "Свои значения",
}


def track(action, names, presets=None):
    p, _, m = motion(action)
    first = 110

    def samples():
        for index, name in enumerate(names):
            mode = name.split("_")[1]
            if presets:
                mode = presets[name]["drive"]
            pts, x = read(name)
            with open(name + ".csv") as stream:
                rows = list(csv.DictReader(stream))[first:]
            axes = [
                "chest.L",
                "abdomen",
                "glute.L",
                "thigh.L",
                "chest.R",
                "upperarm.L",
                "forearm.L",
                "calf.L",
                "back",
            ]
            areas = [[round(float(row[z]), 4) for row in rows] for z in axes]
            issues = [bool(int(r["added_self"]) or int(r["core"])) for r in rows]
            chest = [
                bool(int(r["chest_self"]) or int(r["chest_core"]) or int(r["chest_turn"])) for r in rows
            ]
            yield (
                pts,
                x,
                {
                    "value": index,
                    "title": titles[mode],
                    "line": areas[0],
                    "areas": areas,
                    "issues": issues,
                    "chest": chest,
                    "gain": gains(action, mode),
                    "selected": mode == "body",
                    **(presets[name] if presets else {}),
                },
            )

    clip = pack(action, False, first, p.astype(float) * 1000, m, samples(), horizontal=action != "fast")
    return dict(clip, regional=True, horizontal=action != "fast", stop=len(p) - 71)


if __name__ == "__main__":
    clips = []
    for action in ("side", "turn", "fast"):
        cases = [k for k in sys.argv[1:] if k.startswith(action + "_") and k != "fast_global"]
        if cases:
            clips.append(track(action, cases))
    html = (here.parent / "ChestControl" / "viewer.html").read_text()
    Path("SF7_Regional.html").write_text(
        html.replace("/*TRACKS*/", json.dumps(clips, separators=(",", ":"), allow_nan=False))
    )
