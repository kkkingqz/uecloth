import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

name = sys.argv[1] if len(sys.argv) > 1 else "skirt"
assert name in ("skirt", "substeps6")
run_job(name, [here / "garment.py"], timeout=2400, allow_unattributed=True)
