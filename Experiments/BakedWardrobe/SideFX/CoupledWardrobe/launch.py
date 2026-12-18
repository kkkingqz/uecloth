"""Run the two-way skirt and matched arm-lift controls in fresh Houdini processes."""

import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for case in sys.argv[1:]:
    if case == "skirt":
        args = [here.parent / "MovingChambers/trial_motion.py", "common"]
    else:
        args = [here / "lift.py", case]
    run_job(case, args, timeout=3600, allow_unattributed=True)
