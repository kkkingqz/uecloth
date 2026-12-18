"""Reject replay when the surface, per-body maps or any skinned targets have changed."""

import sys
from pathlib import Path

import numpy as np

previous = Path(sys.argv[1])
for name in ["rig", "surface", "Reserve", "targets", "lift_targets", "skirt_targets", "catalog"]:
    path = Path(name + ".npz")
    with np.load(path) as now, np.load(previous / path) as before:
        assert set(now.files) == set(before.files)
        for field in now.files:
            np.testing.assert_array_equal(
                now[field], before[field], strict=True, err_msg=f"{path}/{field}"
            )
    print("Verified", path, flush=True)
