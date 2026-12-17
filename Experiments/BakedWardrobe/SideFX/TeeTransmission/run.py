"""Serial diagnostic runs, separate Vellum processes and one identical shirt."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "VellumCloth"))
from run import run_job

p0, p3 = map(Path, sys.argv[1:3])
for mode in sys.argv[3:]:
    run_job(
        mode,
        [root / "VellumTee/solve.py", p0, p3 / ("B" if mode == "refB" else "S"), "--diagnose", mode],
        timeout=400,
    )
