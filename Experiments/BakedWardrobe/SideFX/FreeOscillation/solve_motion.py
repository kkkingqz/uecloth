import sys

import hou
import numpy as np
from excitation import poses, signal
from simulate import Motion, run, yup


class Trial(Motion):
    def __init__(self, action, gain):
        self.variant = "active"
        self.blend = 0
        self.pin_damping = 0.01
        self.p, c, self.mat = poses(action)
        self.core = yup(c)
        self.steps = len(self.mat) - 1
        self.extra = signal(self.mat, gain)
        assert not self.extra[:121].any() and not self.extra[-71:].any()

    def configure_solver(self, op):
        field = op.parm("gravityy")
        keys = []
        for i, value in enumerate(self.extra - 9.81):
            key = hou.Keyframe()
            key.setFrame(i + 1)
            key.setValue(float(value))
            key.setExpression("linear()", hou.exprLanguage.Hscript)
            keys.append(key)
        field.setKeyframes(keys)
        actual = np.array([field.evalAtFrame(i + 1) for i in range(len(keys))])
        np.testing.assert_allclose(actual, self.extra - 9.81, atol=1e-5)
        np.save("field.npy", actual)


if __name__ == "__main__":
    run("strong_dense", Trial(sys.argv[1], float(sys.argv[2])))
