"""Compare the same triangle IDs in the source and exported UE garment."""

import ctypes as ct
from pathlib import Path
import numpy as np
import sys, csv
from prepare import frames


def ptr(a):
    return ct.c_void_p(a.ctypes.data)


def mm(x):
    # Match the float32 conversion to mm in PatternShowcase/measure.py.
    return np.ascontiguousarray(x * 1000, dtype="d")


def check(src, d, code):
    lib = ct.CDLL(str(d / "compare.so"))
    lib.compare.restype = None
    f = np.ascontiguousarray(np.load(src / "rig.npz")["faces"], "i")
    t = np.ascontiguousarray(np.load(src / (code + ".npz"))["f"], "i")
    root = d / code
    for key, block, first, b, r in frames(src, code):
        file = root / (key + ".bin")
        assert file.stat().st_size == r.nbytes
        s = np.memmap(file, "f", "r", shape=r.shape)
        rows = np.zeros((len(b), 6), "i")
        for j in range(0, len(b), 36):
            sl = slice(j, j + 36)
            p, v, x = mm(b[sl]), mm(r[sl]), mm(s[sl])
            lib.compare(
                len(p),
                p.shape[1],
                len(f),
                ptr(f),
                ptr(p),
                v.shape[1],
                len(t),
                ptr(t),
                ptr(v),
                ptr(x),
                ptr(rows[sl]),
            )
        with (src / f"block{block}" / code / "measured.csv").open() as stream:
            archive = list(csv.DictReader(stream))[first : first + len(r)]
        assert all(a["clip"] == key for a in archive)
        np.testing.assert_array_equal(
            rows[:, [0, 3]], np.array([[int(a["pairs"]), int(a["self_pairs"])] for a in archive])
        )
        np.savetxt(
            root / (key + "_pairs.csv"),
            rows,
            delimiter=",",
            fmt="%d",
            header="source_skin,skin,new_skin,source_self,self,new_self",
            comments="",
        )
        print(code, key, *np.count_nonzero(rows, axis=0), flush=True)


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
