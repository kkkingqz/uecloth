"""POP Wrangle on the Vellum force input, per-particle acceleration in world space."""

import sys
from pathlib import Path

import hou
import numpy as np
from drives import coefficients, field, gains, motion, region_map, rig

# isort: split
from simulate import Motion, acquire, code, run, yup


def vector_track(name, values):
    vecs = ", ".join("set({:.10f},{:.10f},{:.10f})".format(*v) for v in values)
    return f"vector {name}[] = array({vecs});\n"


class Regional(Motion):
    def __init__(self, action, mode):
        self.variant = "active"
        self.blend = 0
        self.pin_damping = 0.01
        self.p, c, self.mat = motion(action)
        self.steps = len(self.p) - 1
        self.core = yup(c)
        self.action = action
        self.mode = mode

    def animate(self, inputs, settings, ids, t, x, fixed):
        parts, targets, locked = super().animate(inputs, settings, ids, t, x, fixed)
        if self.mode == "base":
            return parts, targets, locked
        scalar = region_map(gains(self.action, self.mode)) * getattr(self, "inertia_scale", 1.0)
        if hasattr(self, "shell_targets"):
            scalar[ids[fixed[: len(ids)]]] = 0
        _, pivot = coefficients(self.mat, self.action)
        rest = rig["vertices_cm"][ids] / 100 - pivot
        attrs = np.zeros((len(x), 3), "f")
        attrs[: len(ids), :2] = rest[:, :2]
        attrs[: len(ids), 2] = scalar[ids]
        assert not attrs[fixed, 2].any()
        hou.session.weights_trp = attrs.tobytes()
        src = code(
            "tissue_weights",
            """
g.addAttrib(hou.attribType.Point,'trp_region',(0.0,0.0,0.0))
g.setPointFloatAttribValuesFromString('trp_region',hou.session.weights_trp)
""",
            [parts[0]],
        )
        np.testing.assert_allclose(
            np.asarray(acquire(src).pointFloatAttribValues("trp_region")).reshape(-1, 3), attrs
        )
        parts[0] = (src, 0)
        force = field(self.mat, ids, scalar, self.action)
        if hasattr(self, "inertia_weights"):
            factor = np.zeros(len(x), "f")
            factor[: len(ids)] = self.inertia_weights[ids]
            hou.session.inertia_factor = factor.tobytes()
            op = code(
                "inertia_factor",
                """
g.addAttrib(hou.attribType.Point,"trp_amp",0.)
g.setPointFloatAttribValuesFromString("trp_amp",hou.session.inertia_factor)
""",
                [parts[0]],
            )
            np.testing.assert_allclose(acquire(op).pointFloatAttribValues("trp_amp"), factor)
            parts[0] = (op, 0)
            force *= factor[None, : len(ids), None]
            force /= np.maximum(1, np.linalg.norm(force, axis=2, keepdims=True) / 30)
            np.save("inertia_factor.npy", factor)
        assert not force[:121].any() and not force[-71:].any()
        np.savez_compressed("drive.npz", acc=force.astype("f"), attrs=attrs)
        return parts, targets, locked

    def configure_solver(self, op):
        if self.mode == "base":
            return
        a, _ = coefficients(self.mat, self.action)
        stop = len(a) - 71
        # Store only active motion plus the two zero endpoints.
        keys = yup(a[120 : stop + 1])
        body = "".join(vector_track(k, keys[:, i]) for i, k in enumerate(("rootacc", "ex", "ey")))
        body += """
float t = clamp(@Frame - 121.0, 0.0, float(len(rootacc)-1));
int i = min(int(floor(t)),len(rootacc)-2);
vector w = v@trp_region;
vector lo = (rootacc[i]+ex[i]*w.x+ey[i]*w.y)*w.z;
vector hi = (rootacc[i+1]+ex[i+1]*w.x+ey[i+1]*w.y)*w.z;
lo /= max(1.0,length(lo)/30.0);
hi /= max(1.0,length(hi)/30.0);
"""
        if hasattr(self, "inertia_weights"):
            body += """
lo *= f@trp_amp;
hi *= f@trp_amp;
lo /= max(1.0,length(lo)/30.0);
hi /= max(1.0,length(hi)/30.0);
"""
        body += """
v@trp_drive = lerp(lo, hi, t-i);
v@force += f@mass * v@trp_drive;
"""
        path = op.node("dopnet1/forces")
        wrangle = path.createNode("popwrangle", "regional_acceleration")
        wrangle.parm("snippet").set(body)
        path.node("FORCE").setInput(0, wrangle)
        Path("force.vfl").write_text(body)
        self.acc_log = []

    def record(self, geo):
        if self.mode != "base" and geo.findPointAttrib("trp_drive"):
            self.acc_log.append(
                np.frombuffer(geo.pointFloatAttribValuesAsString("trp_drive"), "f").reshape(-1, 3)
            )


if __name__ == "__main__":
    motion_run = Regional(*sys.argv[1:])
    run("strong_dense", motion_run)
    if getattr(motion_run, "acc_log", []):
        np.savez_compressed("actual.npz", a=motion_run.acc_log)
