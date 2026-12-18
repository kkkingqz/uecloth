import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for k in sys.argv[1:]:
    action, mode = k.split("_")
    run_job(k, [here / "trial.py", action, mode], timeout=600)
