"""Only accept numeric regional gains, without paths or expressions."""

import json
import sys
from pathlib import Path

from drives import groups


def parse(data):
    if not isinstance(data, dict) or set(data) != {"action", "gain"}:
        raise ValueError("Expected action and gain")
    clip = data["action"]
    if clip not in ("side", "turn", "fast"):
        raise ValueError(clip)
    values = data["gain"]
    if not isinstance(values, dict) or not values or set(values) - set(groups):
        raise ValueError(groups)
    for value in values.values():
        if type(value) not in (float, int) or not 1 <= value <= 11:
            raise ValueError(value)
    return clip, values


if __name__ == "__main__":
    print(parse(json.loads(Path(sys.argv[1]).read_text()))[0] + "_custom")
