import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for name in sys.argv[1:]:
    case, mode = name.split("_")
    run_job(name, [here / "simulate_press.py", case, mode], timeout=1200, allow_unattributed=True)
