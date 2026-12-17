"""Common device monitor and timeout from SF3, serial fresh processes."""

import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

p0, src = map(Path, sys.argv[1:3])
if "--slide" in sys.argv:
    run_job("S", [here / "solve.py", p0, src / "S", "--slide"], timeout=600)
else:
    for k in ("S", "B"):
        run_job(k, [here / "solve.py", p0, src / k], timeout=600)
