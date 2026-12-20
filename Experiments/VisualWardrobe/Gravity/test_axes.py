"""Isolated numerical controls for signs and composition of local directions."""
import unittest
import numpy as np
from scipy.sparse import eye
from scipy.spatial.transform import Rotation

from measure import DIRECTIONS, DOWN, predict


def linear_fields(tensors):
    return {key:tensors@np.array(axis) for key,axis in DIRECTIONS.items()}


class LocalGravity(unittest.TestCase):
    def setUp(self):
        self.r = Rotation.from_euler('xy', [[0,0],[30,0],[90,0],[0,90]], degrees=True).as_matrix()
        self.idx = np.arange(len(self.r))
        self.w = np.eye(len(self.r))

    def test_isotropic(self):
        maps = linear_fields(np.repeat(np.eye(3)[None], len(self.r), axis=0))
        result = predict(maps, self.r, self.w, eye(len(self.r)), self.idx)
        for name in ('zone3','zone5','skin3','vertical'):
            np.testing.assert_allclose(result[name], np.tile(DOWN,(4,1)), atol=1e-10)
        self.assertGreater(np.linalg.norm(result['root3'][2]-DOWN), 1)

    def test_directional(self):
        tensors = np.arange(36).reshape(4,3,3)/10
        result = predict(linear_fields(tensors), self.r, self.w, eye(4), self.idx)
        expected = (self.r @ tensors @ self.r.swapaxes(1,2)) @ DOWN
        for name in ('zone3','zone5','skin3'):
            np.testing.assert_allclose(result[name], expected, atol=1e-10)

    def test_opposite(self):
        maps = linear_fields(np.repeat(np.eye(3)[None], 4, axis=0))
        maps['prone'] *= 3
        result = predict(maps, self.r, self.w, eye(4), self.idx)
        np.testing.assert_allclose(result['zone5'][2], DOWN*3, atol=1e-10)
        np.testing.assert_allclose(result['zone3'][2], DOWN, atol=1e-10)


if __name__ == '__main__':
    unittest.main()
