"""Distances from material points to the loaded body across all source clips."""

from pathlib import Path
import json, sys, csv, ctypes as ct
import numpy as np
from prepare import frames

items = json.loads(Path(__file__).with_name("items.json").read_text())


def heights(g):
    h = np.full(len(g["start"]), np.inf)
    panels = g["panel"]
    region = ~np.isin(panels, ["waistband", "underband"])
    np.minimum.at(h, g["labels"][region], g["uv"][region, 1])
    for tag, level in (("waistband", -20), ("underband", 320)):
        h[np.unique(g["labels"][panels == tag])] = level
    assert np.isfinite(h).all()
    return h


def measure(src, out, selected=()):
    lib = ct.CDLL(str(out / "gaps.so"))
    lib.distances.restype = None
    tri = np.ascontiguousarray(np.load(src / "rig.npz")["faces"], "i")

    def ptr(x):
        return ct.c_void_p(x.ctypes.data)

    with (out / "bands.csv").open("w") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(["item", "row_mm", "points", "median_mm", "near5_pct", "p90_mm", "stand_mm"])
        for code in items:
            if selected and code not in selected:
                continue
            g = np.load(src / (code + ".npz"))
            h = heights(g)
            samples = []
            for name, _, _, skin, cloth in frames(src, code):
                for i in np.linspace(0, len(cloth) - 1, 9, dtype=int):
                    v = np.ascontiguousarray(skin[i], "d")
                    p = np.ascontiguousarray(cloth[i], "d")
                    result = np.empty(len(p), "d")
                    lib.distances(len(p), ptr(p), len(tri), ptr(tri), ptr(v), ptr(result))
                    samples.append(result * 1000)
            np.save(out / (code + "_median.npy"), np.median(samples, axis=0))
            for j in np.unique(np.floor(h / 20).astype(int) * 20):
                mask = (h >= j) & (h < j + 20)
                a = np.asarray(samples)[:, mask]
                w.writerow(
                    [
                        code,
                        j,
                        mask.sum(),
                        round(np.median(a), 2),
                        round(100 * np.mean(a < 5), 1),
                        round(np.percentile(a, 90), 2),
                        round(np.median(a[:9]), 2),
                    ]
                )
            stream.flush()
            uv = g["uv"][g["tri"]] * 0.001
            area = abs(np.linalg.det(uv[:, 1:] - uv[:, :1])).sum() / 2
            print(code, g["mass"].sum() / area, flush=True)


if __name__ == "__main__":
    measure(*map(Path, sys.argv[1:3]), sys.argv[3:])
