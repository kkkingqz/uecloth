"""Change Vellum soft support damping only after the first recoil."""

import sys
from pathlib import Path

import hou
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "RegionalInertia"))
from drives import gains, region_map

sys.path.insert(0, str(here.parent))
from RegionalInertia.trial import Regional, acquire, code, run


class Decay(Regional):
    def __init__(self, action, ratio, mode):
        super().__init__(action, mode)
        self.ratio = ratio
        self.last = len(self.p) - 71 + 6
        self.history = []

    def animate(self, inputs, settings, ids, t, x, fixed):
        inputs, target, fixed = super().animate(inputs, settings, ids, t, x, fixed)
        # The damping mask stays on the torso and pelvis even at unit inertia.
        hou.session.decay_ids = set(np.flatnonzero(region_map(gains(self.action, "body"))[ids]))
        group = code(
            "decay_pins",
            """
selected=g.createPrimGroup('decay_pins')
selected.add([p for p in g.prims() if p.attribValue('type')=='pin' and p.points()[0].number() in hou.session.decay_ids])
""",
            [inputs[1]],
        )
        inputs[1] = (group, 0)
        return inputs, target, fixed

    def configure_solver(self, op):
        super().configure_solver(op)
        self.op = op
        path = op.node("dopnet1/forces")
        prop = path.createNode("vellumconstraintproperty", "tail_damping")
        prop.setParms(
            {"usegroup": 1, "bindgroup": "decay_pins", "dodampingratio": 1, "dampingratio": self.ratio}
        )
        prop.parm("activate").setExpression(f"$FF > {self.last + 1}", hou.exprLanguage.Hscript)
        out = path.node("FORCE")
        prop.setInput(0, out.inputs()[0])
        out.setInput(0, prop)

    def record(self, geo):
        super().record(geo)
        cons = acquire(self.op, 1)
        values = np.frombuffer(cons.primFloatAttribValuesAsString("dampingratio"), "f")
        frame = len(self.history)
        # Vellum sorts primitives on the first step. Keep group membership per frame.
        mask = np.zeros(len(values), bool)
        mask[[p.number() for p in cons.findPrimGroup("decay_pins").prims()]] = True
        if frame == 0:
            self.masks = []
            assert mask.any()
        self.history.append(values)
        self.masks.append(mask)
        if frame in (0, 1, self.last, self.last + 1, self.last + 2):
            print(frame, mask.sum(), np.unique(values[mask]), flush=True)


if __name__ == "__main__":
    trial = Decay(sys.argv[1], float(sys.argv[2]), sys.argv[3])
    run("strong_dense", trial)
    np.savez_compressed("actual.npz", a=trial.acc_log, ratio=trial.history, mask=trial.masks)
