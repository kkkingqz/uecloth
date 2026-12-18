"""SF7 moving pressure chambers on Anny S, using the measured 347 material."""

import os
import sys
from pathlib import Path

import numpy as np
from chambers import expand, falloff

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "ContactResponse"))
from inertia import Dense, amplitude, material, read_preset, run
from partition import split

# isort: split
from drives import gains, region_map
from simulate import yup


class Moving(Dense):
    def __init__(self, name, poses="../targets.npz"):
        cfg = read_preset(os.environ["SF7_PRESET"])
        assert cfg["knee"]
        a = np.load(poses)
        self.name = name
        self.pressure_count = 1 if name == "common" else 3
        self.variant = "active"
        self.blend = 0
        self.pin_damping = 0.01
        self.p = a["p"][a["index"]]
        self.core = yup(a["c"][a["index"]])
        self.mat = a["m"]
        self.steps = len(self.p) - 1
        self.action = "repeat"
        self.mode = "body"
        self.ratio = cfg["tail"]
        self.tail = a["tail"]
        self.last = len(self.p) - 65
        self.inertia_scale = (cfg["gain"] - 1) / 8
        self.inertia_weights = amplitude(cfg)
        self.samples = []
        material(self, cfg)

    def partition(self, x, t, m):
        self.original = t.copy()
        self.rest_shell = x
        self.n = len(x)
        parts = split(x, t, m, self.pressure_count == 3)
        if self.name == "combined":
            rim = np.load("partition.npz")["rim"]
            factor = falloff(x, t, rim)
            # Match the changing mobility of the support to the added inertia.
            parts[2][: self.n] *= factor
            self.ramp = factor
            np.save("falloff.npy", factor)
        # The common-shell control has neither fixed rims nor extra constraints.
        return parts if self.pressure_count == 3 else (x, t, m)

    def shell_targets(self, ids):
        if self.name == "combined":
            self.inertia_weights[ids] *= self.ramp[: len(ids)]
        skin = yup(self.p[:, ids])
        caps = []
        for i in range(len(ids), self.n):
            ring = skin[:, self.original[self.original[:, 2] == i, 0]]
            center = ring.mean(1)
            # On taller rigs, float32 summation can disagree with the rest cap.
            # Keep prior captures stable if the initial center already agrees.
            if hasattr(self, "rest_shell") and not np.allclose(
                center[0], self.rest_shell[i], atol=1e-7, rtol=1e-7
            ):
                center = ring.mean(1, dtype=np.float64).astype(skin.dtype)
            caps.append(center)
        base = np.concatenate([skin, np.stack(caps, axis=1)], axis=1)
        self.expected = np.count_nonzero(region_map(gains(self.action, "body"))[ids])
        if self.pressure_count == 1:
            return base
        data = dict(np.load("partition.npz"))
        self.expected -= np.count_nonzero(region_map(gains(self.action, "body"))[ids[data["rim"]]])
        return expand(base, data)

    def colliders(self):
        core = super().colliders()
        if self.name == "body":
            return core
        from wardrobe import colliders

        return colliders(self, core)

    def record(self, geo):
        super().record(geo)
        if self.name != "body":
            raw = np.frombuffer(geo.pointFloatAttribValuesAsString("trp_drive"), "f").reshape(-1, 3)
            assert not raw[self.fabric_start :].any()
            ring = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)[
                self.fabric_start : self.fabric_start + 104
            ]
            with open("edge.log", "a") as log:
                print(
                    len(self.samples) - 1,
                    ring[:, 1].mean() * 1000,
                    np.linalg.norm(ring - np.roll(ring, 1, axis=0), axis=1).sum() * 1000,
                    file=log,
                )

    def animate(self, inputs, settings, ids, t, x, fixed):
        parts, target, locked = super().animate(inputs, settings, ids, t, x, fixed)
        if self.name == "body":
            return parts, target, locked
        from wardrobe import dress

        return dress(self, parts, target, locked)


if __name__ == "__main__":
    trial = Moving(sys.argv[1])
    run("strong_dense", trial)
    np.save("acceleration.npy", trial.samples)
