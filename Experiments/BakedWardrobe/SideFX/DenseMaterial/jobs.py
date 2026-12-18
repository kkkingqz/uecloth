import sys
from pathlib import Path

from cases import CASES

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for name in sys.argv[1:]:
    run_job(
        name,
        [here / "experiment_dense.py", *map(str, CASES[name])],
        timeout=3600,
        allow_unattributed=True,
    )
