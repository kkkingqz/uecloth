"""Locate failing frames from inspect_frames.py against the full skin."""

import sys
import ctypes as ct
from pathlib import Path
import numpy as np
from prepare import frames
from bands import rows

src, root = map(Path, sys.argv[1:3])
lib = ct.CDLL(str(root / "gaps.so"))
lib.classify.restype = None
skin = np.ascontiguousarray(np.load(src / "rig.npz")["faces"], "i")
g = np.load(src / "W49.npz")
tri = np.ascontiguousarray(g["f"], "i")
h = rows(g)


def ptr(a):
    return ct.c_void_p(a.ctypes.data)


print("case,clip,frame,skin_upper_or_band,skin_free,self_upper_or_band,self_free")
for key, _, _, b, x in frames(src):
    for case in sys.argv[3:]:
        trial = root / case
        if not (trial / (key + ".bin")).exists():
            continue
        check = np.loadtxt(trial / (key + "_frames.csv"), skiprows=1, delimiter=",")
        y = np.memmap(trial / (key + ".bin"), "f", "r", shape=x.shape)
        for i in np.where(check[:, 1:3].any(axis=1))[0]:
            p = np.ascontiguousarray(b[i], "d") * 1000
            q = np.ascontiguousarray(y[i], "d") * 1000
            counts = np.zeros(4, "i")
            lib.classify(len(skin), ptr(skin), ptr(p), len(tri), ptr(tri), ptr(q), ptr(h), ptr(counts))
            np.testing.assert_array_equal(counts.reshape(2, 2).sum(axis=1), check[i, 1:3])
            print(case, key, i, *counts, sep=",")
