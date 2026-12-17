"""SF5. Keep P1.5 point numbering and measure the same recorded motion on both topologies."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "VellumTee"))
from analyze_tee import analyze

p0, p1, p3, job = map(Path, sys.argv[1:5])
name = sys.argv[5]
if name == "reduced":
    raw = np.load(job / "dense/shirt_cm.npy")
    np.save(job / "reduced/shirt_cm.npy", np.ascontiguousarray(raw[:, :1615]))
analyze(p0, p1, p3, job, job / name, "S", dense=name == "dense")
