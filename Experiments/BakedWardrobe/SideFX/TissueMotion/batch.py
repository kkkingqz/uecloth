import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for case in sys.argv[1:]:
    run_job(case, [here / "simulate.py", case], timeout=1200)
