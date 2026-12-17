"""Run each operation in a fresh process, releasing the single SF1 seat between calls."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from hython_probe import available


def run(folder):
    root = Path.home() / "bin/sidefx"
    hfs = root / "hfs22.0.508"
    wrapper = root / "hython-trp"
    if wrapper.read_bytes() != (here.parent / "hython-trp").read_bytes():
        raise RuntimeError("Check SF1 wrapper and license filter")
    for op in ("create", "wave", "repeat"):
        if available(hfs) != 1:
            raise RuntimeError("Engine Indie seat unavailable")
        start = time.monotonic()
        with (folder / (op + ".log")).open("x") as log:
            proc = subprocess.run(
                [wrapper, here / "scene.py", op],
                cwd=folder,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=150,
                check=False,  # Log the exit code and license state before check_returncode().
            )
        end = time.monotonic()
        free = available(hfs)
        while not free and time.monotonic() - end < 30:
            time.sleep(0.5)
            free = available(hfs)
        print(
            json.dumps(
                {
                    "op": op,
                    "seconds": round(end - start, 3),
                    "exit": proc.returncode,
                    "released": free,
                    "release_s": round(time.monotonic() - end, 3),
                }
            ),
            flush=True,
        )
        proc.check_returncode()
        if free != 1:
            raise RuntimeError("License not yet available")


if __name__ == "__main__":
    os.umask(0o077)
    run(Path(sys.argv[1]).resolve())
