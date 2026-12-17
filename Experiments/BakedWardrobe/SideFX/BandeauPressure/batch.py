import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for name in sys.argv[2:]:
    run_job(name, [here / "simulate.py", sys.argv[1], name], timeout=420)
