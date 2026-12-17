"""Run SF6.6 material controls and the soft torso using the same T-shirt."""

import sys
from pathlib import Path

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "VellumCloth"))
from run import run_job

p0, src, iterations = sys.argv[1:4]
for mode in sys.argv[4:]:
    assert mode in ("bare", "grip", "bare_torso", "grip_torso")
    run_job(
        "S_" + mode,
        [
            d / "VellumTee/solve.py",
            p0,
            src,
            "--lift",
            "--woven",
            "--iterations",
            iterations,
            "--chest",
            mode,
            "253" if mode.startswith("bare") else "211",
        ],
        timeout=1800,
        allow_unattributed=True,
    )
