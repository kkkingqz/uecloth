"""One row per pair. Time measures successful Houdini jobs only."""

import csv, json, sys
from pathlib import Path


def costs(root):
    with (root / "summary.csv").open() as stream:
        for row in csv.DictReader(stream):
            k, c = row["body"], row["item"]
            pair = root / "Room" / k / c
            values = dict(
                body=k, item=c, new_solve=int(k != "S"), stream_bytes=(pair / "sf7.bin").stat().st_size
            )
            support = pair / "support.bin"
            values["map_bytes"] = support.stat().st_size if support.is_file() else 0
            for b in range(3):
                d = root / k / f"block{b}" / c
                job = json.loads((d / "exit.json").read_text())
                assert job["name"] == c and job["exit"] == 0
                values[f"seconds_{b}"] = round(job["elapsed_s"], 2)
                gpu = json.loads((d / "telemetry.json").read_text())
                values[f"gpu_pid_known_{b}"] = int(gpu.get("gpu_pid") is not None)
            yield values


if __name__ == "__main__":
    root = Path(sys.argv[1])
    rows = list(costs(root))
    assert len(rows) == 15
    with (root / "costs.csv").open("w") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
