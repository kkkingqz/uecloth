"""Declaration of the single delayed damping parameter for SF7."""

import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "RegionalInertia"))
from regional_settings import parse


def configuration(path):
    values = json.loads(Path(path).read_text())
    ratio = values.pop("tail_damping")
    if type(ratio) not in (int, float) or not 0 <= ratio <= 0.2:
        raise ValueError("Expected tail_damping between 0 and 0.2")
    action, _ = parse(values)
    return action, ratio, values


def params(name):
    action, key = name.split("_")
    if key == "custom":
        clip, ratio, _ = configuration("settings.json")
        assert clip == action
        return "custom", ratio
    return "body", float(key) if key != "body" else 0.01


if __name__ == "__main__":
    action, _, _ = configuration(sys.argv[1])
    print(action + "_custom")
