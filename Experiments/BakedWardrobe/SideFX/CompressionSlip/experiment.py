import sys
from functools import partial
from pathlib import Path

from pad import body, config, end, garment, target

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "HemisphereSlip"))
from simulate import run_layers

case = sys.argv[1]
cfg = config(case)
strip = garment(cfg)
n = len(strip[0]) + len(strip[2]) - 1
run_layers(case, cfg, end(cfg) + 67, body(), strip, partial(target, cfg), n, "sf63", anchor=0.0080001)
