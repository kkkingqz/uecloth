"""Collect trial summaries and verify per-clip telemetry."""

import csv
import re
from pathlib import Path
import sys

root = Path(sys.argv[1])
cases = ("Sharp", "Blend", "Firm", "FirmBlend", "Eight", "Repeat", "Dense")
with (root / "comparison.csv").open("w") as out:
    writer = None
    for case in cases:
        d = root / case
        log = (d / "log").read_text()
        rows = list(csv.DictReader((d / "results.csv").read_text().splitlines()))
        n = sum(int(r["frames"]) for r in rows)
        assert (len(rows), n) == ((2, 316) if case in ("Eight", "Repeat", "Dense") else (13, 2247))
        assert f"TRP_SURFACE_VERIFIED {n}" in log
        if writer is None:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(
                ["case", *rows[0], "proxy_n", "pin_cm", "body_cm", "previous_cm", "solve_ms"]
            )
        for r in rows:
            assert int(r["rest_n"]) == 7915 and float(r["rest_max_mm"]) < 0.0001
            trace = re.search(
                r"TRP_SKIRT "
                + r["clip"]
                + r" n=(\d+) proxy=(\d+) pin_cm=(\S+) body_cm=(\S+) previous_cm=(\S+) solve_ms=(\S+)",
                log,
            )
            assert trace[1] == r["frames"] and float(trace[3]) == float(trace[4]) == 0
            writer.writerow([case, *r.values(), *trace.groups()[1:]])
        print(
            case, n, sum(int(r["skin_frames"]) for r in rows), sum(int(r["self_frames"]) for r in rows)
        )
