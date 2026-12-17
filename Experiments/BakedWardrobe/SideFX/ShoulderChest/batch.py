import sys
from pathlib import Path

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "VellumCloth"))
from run import run_job

p0, src = map(Path, sys.argv[1:3])
for mode in sys.argv[3:]:
    assert mode in ("bare", "grip", "hard", "slick")
    run_job(
        "S_" + mode,
        [
            d / "VellumTee/solve.py",
            p0,
            src,
            "--lift",
            "--chest",
            mode,
            "253" if mode == "bare" else "211",
        ],
        timeout=1200,
        allow_unattributed=True,
    )
