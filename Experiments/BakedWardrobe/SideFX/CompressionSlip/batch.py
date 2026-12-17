"""One process per simulation, with the SF3 GPU monitor."""

import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for case in sys.argv[1:]:
    run_job(case, [here / "experiment.py", case], timeout=300)
