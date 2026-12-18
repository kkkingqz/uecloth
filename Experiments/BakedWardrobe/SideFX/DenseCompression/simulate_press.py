"""Physical contact between a tensioned textile and a pressurised skin. Static skeleton."""

import os
import sys
from pathlib import Path

import hou
import numpy as np
from textile import BELTS, END, SETTLE, sheet

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "TissueMotion"))
# isort: split
from simulate import animated, code, constraints, geometry, node, run, yup

# isort: split
from motion_support import exterior
from tracks import reserve, rig


class Test:
    steps = END
    variant = "active"
    pin_damping = 0.01

    def __init__(self, case, full):
        self.case = case
        self.volume_exp, self.volume_scale = 9, 1.0
        if "SF7_PRESET" in os.environ:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "DenseMaterial"))
            from studio_preset import material, read_preset

            material(self, read_preset(os.environ["SF7_PRESET"]))
        self.full = full
        if case == "capcheck":
            self.steps = SETTLE

    def skin(self, src):
        assert len(src["faces"]) == 137100
        return src

    def colliders(self):
        core = reserve["v"] * 0.001
        ids, f = exterior()
        v = np.vstack([core, rig["vertices_cm"][ids] * 0.01])
        hou.session.colliders = geometry(
            yup(v), np.vstack([reserve["f"], f + len(core)]), np.zeros(len(v), bool)
        )
        return code("rigid", "g.merge(hou.session.colliders)")

    def garment(self):
        return sheet("strip" if self.case in ("local", "capcheck", "cap", "single") else self.case)

    def animate(self, inputs, settings, ids, t, x, fixed):
        settings.update(veldamping=0.0)
        if not self.full:
            settings.update(collisionsiter=2, postcollisioniter=0)
        chamber = self.case in ("local", "capcheck", "cap", "single")
        if chamber:
            from chamber import local_pressure

            inputs, x, fixed = local_pressure(
                inputs,
                t,
                x,
                fixed,
                self.case != "local",
                self.case != "single",
                self.volume_scale,
                self.volume_exp,
            )
        path, rest, tri, grip = self.garment()
        hou.session.cover = geometry(yup(rest), tri, grip)
        cloth = constraints(
            code("rest_garment", "g.merge(hou.session.cover)"),
            "garment",
            {
                "constrainttype": "cloth",
                "domass": "calcvarying",
                "density": 0.35,
                "dothickness": "on",
                "thickness": 0.0008,
                "pingroup": "fixed",
                "pintype": "hard",
                "pinrotation": "none",
                "matchanimation": 1,
                "stretchstiffness": 1.0,
                "stretchstiffnessexp": "3",
                "stretchdampingratio": 0.025,
                "bendstiffness": 1.0,
                "bendstiffnessexp": "-4",
                "benddampingratio": 0.02,
            },
        )
        layers = [
            node("merge", label, inputs=[src, (cloth, k)])
            for k, (label, src) in enumerate(zip(("layers", "constraints"), inputs))
        ]
        if "SF7_PRESET" in os.environ:
            from solve import acquire
            from studio_preset import inspect_constraints

            inspect_constraints(acquire(*inputs[1]))
        # Preserve lengths from rest. Position targets are kinematic only on gripped edges.
        targets = np.concatenate([np.broadcast_to(x, (len(path), *x.shape)), yup(path)], axis=1)
        if self.case in BELTS or getattr(self, "settled_start", False):
            # Start the free belt on a gravity-settled body. Keep all original skin rest constraints.
            with np.load("../strip_fast/trajectory.npz") as relaxed:
                np.testing.assert_array_equal(relaxed["ids"], ids)
                settled = yup(relaxed["x"][SETTLE, : len(x)])
            targets[0, : len(x)][~fixed] = settled[~fixed]
        drive = animated("grips", targets, (layers[0], 0))
        locked = np.r_[fixed, grip]
        mass = np.asarray(layers[0].geometry().pointFloatAttribValues("mass"))
        assert (mass[locked] == 0).all() and (mass[~locked] > 0).all()
        np.savez("garment.npz", path=path, rest=rest, f=tri, grip=grip, n=len(x))
        return [(drive, 0), (layers[1], 0)], targets, locked


if __name__ == "__main__":
    run(
        "strong_dense_vent" if sys.argv[1] == "single" else "strong_dense",
        Test(sys.argv[1], sys.argv[2] == "full"),
    )
