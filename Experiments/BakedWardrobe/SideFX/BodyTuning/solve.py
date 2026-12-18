import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
from run import run_job

if __name__ == "__main__":
    for name, gain, damping in [("natural", 1, 0.06), ("long", 9, 0)]:
        run_job(
            name,
            [here / "anchor.py", str(gain), str(damping), "1"],
            timeout=720,
            allow_unattributed=True,
        )
