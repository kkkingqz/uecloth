"""Validate one exported clip setting before starting Houdini."""

import json
import sys
from pathlib import Path

ranges = {
    "shoulder_transfer": ("shaped", 0, 1.25),
    "ramp_transfer": ("ramp", 0, 1.49),
    "velocity_blend": ("pulse", 0, 0.98),
    "pin_damping": ("damping", 0.01, 0.2),
}


def case(config):
    if not isinstance(config, dict) or len(config) != 1:
        raise ValueError("Expected exactly one control")
    key, value = next(iter(config.items()))
    name, minimum, maximum = ranges[key]
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValueError(key)
    return f"{name}_{value:g}"


if __name__ == "__main__":
    print(case(json.loads(Path(sys.argv[1]).read_text())))
