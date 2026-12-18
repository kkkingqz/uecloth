"""Map SF7 Studio controls to Vellum. Stiffness is interpolated in log10 space."""

import json
import math
from pathlib import Path


def read_preset(path):
    data = json.loads(Path(path).read_text())
    if data["format"] != "TRP-SF7-2" or data["body"] != "Anny S":
        raise ValueError("Expected TRP-SF7-2, Anny S")

    def bounded(value, low, high):
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError((value, low, high))

    for name, low, high in [
        ("gain", 1, 11),
        ("tail", 0, 0.12),
        ("limit", 1, 30),
        ("stretch", 0, 125),
        ("mobility", 20, 150),
        ("volume", 0, 100),
    ]:
        bounded(data[name], low, high)
    if len(data["amp"]) != 9 or any(type(data[k]) is not bool for k in ("knee", "cap")):
        raise ValueError("Invalid region or joint controls")
    for value in data["amp"]:
        bounded(value, 0, 2.5)
    return data


def material(obj, data):
    def split(exp):
        power = math.floor(exp)
        return 10 ** (exp - power), power

    obj.membrane_scale, obj.membrane_exp = split(3 - data["stretch"] / 50)
    obj.volume_scale, obj.volume_exp = split(-3 + 12 * data["volume"] / 100)
    obj.support_travel = data["mobility"] / 100
    print(
        "SF7 preset",
        obj.membrane_scale,
        obj.membrane_exp,
        obj.volume_scale,
        obj.volume_exp,
        obj.support_travel,
        flush=True,
    )


def inspect_constraints(geo):
    import numpy as np

    stats = {}
    for p in geo.prims():
        kind = p.attribValue("type")
        if kind in ("pressure", "distance"):
            stats.setdefault(kind, []).append(p.attribValue("stiffness"))
    data = {k: [len(v), float(np.min(v)), float(np.max(v))] for k, v in stats.items()}
    Path("constraint_values.json").write_text(json.dumps(data, indent=2))
    print("Vellum constraints", data, flush=True)


if __name__ == "__main__":
    import os

    import numpy as np
    from experiment_dense import Dense, run

    cfg = read_preset(os.environ["SF7_PRESET"])
    trial = Dense(1, 1, 9, cfg["gain"], cfg["tail"], cfg["knee"])
    material(trial, cfg)
    run("strong_dense", trial)
    np.save("peak_accel.npy", trial.samples)
