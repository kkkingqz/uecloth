"""Parse a locally saved inertia experiment."""

import json
import sys
from pathlib import Path


def case(data):
    if not isinstance(data, dict) or data.keys() != {"action", "inertia_gain"}:
        raise ValueError("Expected action and inertia_gain")
    action, gain = data["action"], data["inertia_gain"]
    if action not in ("pulse", "fast", "slow") or type(gain) not in (int, float):
        raise ValueError(data)
    if not 1 <= gain <= (11 if action == "pulse" else 9) or round(gain, 2) != gain:
        raise ValueError(gain)
    return f"{action}_{gain:g}"


if __name__ == "__main__":
    print(case(json.loads(Path(sys.argv[1]).read_text())))
