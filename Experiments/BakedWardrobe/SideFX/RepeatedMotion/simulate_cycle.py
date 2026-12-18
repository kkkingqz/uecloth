"""Houdini Vellum, persistent simulation across all changes in direction."""

import sys

import hou
import numpy as np

from sequence import here, schedule

sys.path.insert(0, str(here.parent / "OscillationDecay"))
from settle import Decay, run
from simulate import yup

from joints import knees


class Cycle(Decay):
    def __init__(self, mode):
        assert mode in ("reference", "gated", "knees")
        super().__init__("repeat", 0.06, "body")
        _, tail = schedule(self.p)
        self.tail = tail if mode != "reference" else np.zeros_like(tail)

        if mode == "knees":
            self.p = knees(self.p, self.mat)
            self.core = yup(knees(self.core[:, :, [0, 2, 1]] * [1, -1, 1], self.mat))

    def configure_solver(self, op):
        super().configure_solver(op)
        node = op.node("dopnet1/forces/tail_damping")
        node.parm("activate").deleteAllKeyframes()
        node.parm("activate").set(1)
        blocks = np.flatnonzero(np.diff(np.r_[False, self.tail, False])).reshape(-1, 2)
        active = " || ".join(f"($FF > {i} && $FF <= {j})" for i, j in blocks)
        if active:
            node.parm("dampingratio").setExpression(
                f"if({active}, {self.ratio:.8f}, 0.01)", hou.exprLanguage.Hscript
            )
        else:
            node.parm("dampingratio").set(0.01)
        print("tail", blocks, flush=True)


if __name__ == "__main__":
    trial = Cycle(sys.argv[1])
    run("strong_dense", trial)
    np.savez_compressed("actual.npz", a=trial.acc_log, ratio=trial.history, mask=trial.masks)
