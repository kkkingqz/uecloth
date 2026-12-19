"""Measure real discontinuities at clip boundaries in the UE1.3 reference and hybrid exports."""

from pathlib import Path
import csv, sys
import numpy as np


def distance(a, b):
    return round(float(np.percentile(np.linalg.norm(a - b, axis=1), 95) * 1000), 3)


def rows(root):
    with (root / "results.csv").open() as stream:
        for r in csv.DictReader(stream):
            k, c, name = r["body"], r["item"], r["clip"]
            first, n = int(r["first"]), int(r["frames"])
            folder = root / k / ("block" + r["block"]) / c
            body, cloth = (
                np.load(folder / (tag + ".npy"), mmap_mode="r")[first : first + n]
                for tag in ["body", "cloth"]
            )
            out = root / "UE" / k
            if r["variant"] == "contact" and k == "S":
                out = out / "contact"
            sim = np.memmap(out / c / (name + ".bin"), mode="r", dtype="f", shape=cloth.shape)
            assert np.array_equal(sim[0], cloth[0])
            yield dict(
                body=k,
                item=c,
                clip=name,
                block=r["block"],
                variant=r["variant"],
                skin_loop_mm=distance(body[-1], body[0]),
                source_loop_mm=distance(cloth[-1], cloth[0]),
                shown_loop_mm=distance(sim[-1], sim[0]),
                source_step_mm=distance(cloth[0], cloth[1]),
                shown_step_mm=distance(sim[0], sim[1]),
                first_step_delta_mm=distance(sim[1], cloth[1]),
            )


if __name__ == "__main__":
    data = list(rows(Path(sys.argv[1])))
    assert len(data) == 195
    with Path(sys.argv[2]).open("w") as out:
        writer = csv.DictWriter(out, fieldnames=data[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
