"""Run one Vellum solver at a time. Each dressed run loads a matched gravity cache."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "VellumCloth"))
from run import run_job

p0, p3 = map(Path, sys.argv[1:3])
for case in sys.argv[3:]:
    body, mode = case.split("_", 1)
    assert body in ["S", "B"]
    args = [root / "VellumTee/solve.py", p0, p3 / body, "--lift"]
    assert mode in {"bare", "grip", "slick", "bare_six", "grip_six", "hard"}
    run_job(
        case,
        [*args, "--chest", mode, "253" if mode.startswith("bare") else "211"],
        timeout=1200,
        allow_unattributed=True,
    )
