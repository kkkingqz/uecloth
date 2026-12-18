"""Repeated movement with actual Vellum constraints on the high resolution skin."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "RepeatedMotion"))
from simulate_cycle import Cycle, run, yup

# isort: split
import hou
from drives import gains, region_map, rig
from trial import acquire, code


class Dense(Cycle):
    def __init__(self, membrane, travel, pressure, gain, tail, corrected):
        data = np.load("../targets.npz")
        self.variant = "active"
        self.blend = 0
        self.pin_damping = 0.01
        self.p = data["p" if corrected else "raw"][data["index"]]
        self.mat = data["m"]
        self.core = yup(data["c" if corrected else "raw_core"][data["index"]])
        self.steps = len(self.p) - 1
        self.action = "repeat"
        self.mode = "body"
        self.ratio = tail
        self.tail = data["tail"]
        self.last = len(self.p) - 71 + 6
        self.inertia_scale = (gain - 1) / 8
        self.membrane_exp = int(membrane)
        self.support_travel = travel
        self.volume_exp = int(pressure)
        self.samples = []
        assert len(rig["faces"]) == 137100 and self.p.shape == (437, 68558, 3)
        self.expected = np.count_nonzero(region_map(gains("repeat", "body")))

    def animate(self, inputs, settings, ids, t, x, fixed):
        # The constraints and vertex attributes are static. Only positions are animated.
        # Freeze the SOP outputs upstream of the position keys and the DOP damping switch.
        hou.session.trp_static = acquire(*inputs[0]).freeze()
        inputs[0] = (code("fixed_rest_attributes", "g.merge(hou.session.trp_static)"), 0)
        parts, targets, fixed = super().animate(inputs, settings, ids, t, x, fixed)
        hou.session.trp_constraints = acquire(*parts[1]).freeze()
        parts[1] = (code("fixed_rest_constraints", "g.merge(hou.session.trp_constraints)"), 0)
        return parts, targets, fixed

    def record(self, geo):
        # Check the force and the actual pin group, including all damping transitions.
        t = len(self.samples)
        a = np.frombuffer(geo.pointFloatAttribValuesAsString("trp_drive"), "f").reshape(-1, 3)
        assert np.isfinite(a).all()
        if t in (0, 1, 120, 138, 276, 436) or self.tail[t] != self.tail[t - 1]:
            cons = acquire(self.op, 1)
            damp = np.frombuffer(cons.primFloatAttribValuesAsString("dampingratio"), "f")
            pins = [p.number() for p in cons.findPrimGroup("decay_pins").prims()]
            assert len(pins) == self.expected, (t, len(pins), self.expected)
            np.testing.assert_allclose(damp[pins], self.ratio if self.tail[t] else 0.01, atol=1e-7)
            print("pins", t, len(pins), damp[pins[0]], flush=True)
        self.samples.append(np.linalg.norm(a, axis=1).max())


if __name__ == "__main__":
    task = Dense(*map(float, sys.argv[1:]))
    run("strong_dense", task)
    np.save("peak_accel.npy", task.samples)
