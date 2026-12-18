import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for k in sys.argv[1:]:
    action, amount = k.split("_")
    run_job(k, [here / "solve_motion.py", action, amount], timeout=600)
