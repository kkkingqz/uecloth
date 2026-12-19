"""Run serially in blockN/. A private launcher allows profiling TBB concurrency."""

import argparse
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "VellumCloth"))
import run

parser = argparse.ArgumentParser()
parser.add_argument("item", choices=["W09", "W21", "W30", "W44", "W49", "free"])
parser.add_argument("--threads", type=int, required=True, choices=[1, 4, 8, 12, 16, 24, 32])
parser.add_argument("--steps", type=int, default=0)
parser.add_argument("--directory")
args = parser.parse_args()
src = (here.parent / "hython-trp").read_text()
key = "export PXR_WORK_THREAD_LIMIT=1"
assert src.count(key) == 1
if args.threads != 1:
    src = src.replace(
        key, f"unset PXR_WORK_THREAD_LIMIT; export HOUDINI_MAXTHREADS={args.threads}; ulimit -s 262144"
    )
run.root = (Path("..") / f"launcher-{args.threads}").resolve()
run.root.mkdir(exist_ok=True)
exe = run.root / "hython-trp"
exe.write_text(src)
exe.chmod(0o700)
run.run_job(
    args.directory or args.item,
    [here / "coupled.py", args.item, str(args.steps)],
    timeout=600 if args.steps else 14400,
    allow_unattributed=True,
)
