"""Run the SF4 solver with the P1.5 midpoint mesh."""

import sys
from pathlib import Path

here = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(here / "VellumCloth"))
from run import run_job

p0, src = map(Path, sys.argv[1:3])
run_job("dense", [here / "VellumTee/solve.py", p0, src / "S", "--dense"], timeout=1200)
