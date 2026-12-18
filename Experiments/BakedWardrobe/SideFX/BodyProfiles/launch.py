import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

run_job("free", [here / "simulate_body.py"], timeout=3000, allow_unattributed=True)
