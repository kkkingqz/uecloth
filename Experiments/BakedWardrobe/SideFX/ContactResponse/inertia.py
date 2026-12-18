"""Apply region multipliers to the added acceleration only. No residual displacement edit."""

import os
import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "DenseMaterial"))
from experiment_dense import Dense, run
from studio_preset import material, read_preset

# isort: split
from drives import groups, rig


def amplitude(cfg):
    labels = np.array([s.split(".")[0] for s in rig["zones"][1:]])
    w = rig["region_weights"][:, 1:].astype(float)
    by_zone = np.column_stack([w[:, labels == key].sum(1) for key in groups])
    return by_zone @ np.array(cfg["amp"]) / np.maximum(by_zone.sum(1), 1.0e-9)


if __name__ == "__main__":
    cfg = read_preset(os.environ["SF7_PRESET"])
    trial = Dense(1, 1, 9, cfg["gain"], cfg["tail"], cfg["knee"])
    trial.inertia_weights = amplitude(cfg)
    material(trial, cfg)
    run("strong_dense", trial)
    np.save("peak_accel.npy", trial.samples)
