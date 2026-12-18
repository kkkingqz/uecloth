import sys
from pathlib import Path

from decay_config import params

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

for name in sys.argv[1:]:
    action = name.split("_")[0]
    mode, ratio = params(name)
    run_job(name, [here / "settle.py", action, str(ratio), mode], timeout=600)
