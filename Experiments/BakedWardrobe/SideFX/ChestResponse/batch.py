import sys
from pathlib import Path

here = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(here / "VellumCloth"))
from run import run_job

p0, p3 = map(Path, sys.argv[1:3])
for mode in sys.argv[3:]:
    run_job(mode, [here / "VellumTee/solve.py", p0, p3 / "S", "--chest", mode, "211"], timeout=600)
