"""Animated supports. Only target positions change, the constraint rest state is fixed."""

import sys
from pathlib import Path

import hou
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "StandingGravity"))
from experiment import code, geometry, run
from motion_support import band, exterior, obstacle
from solve import acquire, constraints, node
from tracks import reserve


def yup(p):
    return np.ascontiguousarray(p[..., [0, 2, 1]] * [1, 1, -1], "f")


def at(points, t):
    t = np.clip(t, 0, len(points) - 1)
    j = int(t)
    return (points[j] + (points[min(j + 1, len(points) - 1)] - points[j]) * np.float32(t - j)).astype(
        "f"
    )


def animated(name, seq, base):
    setattr(hou.session, name, lambda t: at(seq, t))
    return code(
        name,
        f"g.setPointFloatAttribValuesFromString('P',hou.session.{name}(hou.frame()-1).tobytes())",
        [base],
    )


class Motion:
    def __init__(self, case):
        name, self.variant = case.split("_")
        self.blend = 0.98 if self.variant in ("follow", "panel", "band", "shelf", "rail") else 0.0
        data = np.load("../" + name + ".npz")
        self.p = data["p"]
        self.mat = data["m"]
        self.core = yup(data["c"])
        self.steps = len(self.p) - 1

    def skin(self, rig):
        if self.variant == "panel":
            # Keep P0 on the rest of the body. The front patch has one closed rim.
            active = rig["region_weights"][:, 1:4].sum(1) > 0.05
            return {
                "vertices_cm": rig["vertices_cm"],
                "faces": rig["faces"],
                "mobility": rig["mobility"] * active,
            }
        return rig

    def colliders(self):
        hou.session.core_geo = geometry(self.core[0], reserve["f"], np.zeros(len(self.core[0]), bool))
        base = animated("core_pose", self.core, (code("core_rest", "g.merge(hou.session.core_geo)"), 0))
        if self.variant in ("shelf", "rail"):
            v, f = obstacle(len(self.p), self.variant)
            np.savez("tool.npz", v=v, f=f)
            seq = yup(v)
        elif self.variant == "band":
            idx, f = exterior()
            seq = yup(self.p[:, idx])
        else:
            return base
        hou.session.extra = geometry(seq[0], f, np.zeros(len(seq[0]), bool))
        obj = animated("obstacle_pose", seq, (code("obstacle", "g.merge(hou.session.extra)"), 0))
        return node("merge", "colliders", inputs=[(base, 0), (obj, 0)])

    def animate(self, inputs, settings, ids, t, x, fixed):
        if hasattr(self, "shell_targets"):
            targets = self.shell_targets(ids)
        else:
            targets = yup(self.p[:, ids])
            caps = [targets[:, t[t[:, 2] == i, 0]].mean(1) for i in range(len(ids), len(x))]
            targets = np.concatenate([targets, np.stack(caps, axis=1)], axis=1)
        np.testing.assert_allclose(targets[0], x, atol=1.0e-7)
        if self.variant == "carry":
            from reference import frames

            inputs = frames(self.mat, ids, inputs, animated, yup)
        if self.variant != "strong":
            settings["veldamping"] = 0.0
        if self.variant == "zero":
            settings["gravityy"] = 0.0
        if self.variant == "band":
            path, rest, f, grip = band(self.mat)
            np.savez("tool.npz", v=path, rest=rest, f=f, grip=grip)
            hou.session.band = geometry(yup(rest), f, grip)
            fabric = constraints(
                code("band", "g.merge(hou.session.band)"),
                "fabric",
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
            inputs = [
                (node("merge", label, inputs=[src, (fabric, k)]), 0)
                for k, (label, src) in enumerate(zip(("layers", "constraints"), inputs))
            ]
            fixed = np.r_[fixed, grip]
            targets = np.concatenate([targets, yup(path)], axis=1)
            mass = np.array(acquire(*inputs[0]).pointFloatAttribValues("mass"))
            assert np.all(mass[fixed] == 0) and np.all(mass[~fixed] > 0)
        target = animated("anchors", targets, inputs[0])
        if self.blend:
            vel = np.gradient(targets, axis=0) * 60
            hou.session.speed = lambda t: at(vel, t)
            target = code(
                "velocities",
                """
if not g.findPointAttrib("v"):
    g.addAttrib(hou.attribType.Point,'v',(0.0,0.0,0.0))
g.setPointFloatAttribValuesFromString('v',hou.session.speed(hou.frame()-1).tobytes())
""",
                [(target, 0)],
            )
        return [(target, 0), inputs[1]], targets, fixed


if __name__ == "__main__":
    fixture = Motion(sys.argv[1])
    run("strong_dense", fixture)
