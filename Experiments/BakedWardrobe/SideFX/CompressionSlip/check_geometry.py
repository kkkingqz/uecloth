"""Cross-check clipped volumes, the raster and UV probes with analytic fixtures."""

import numpy as np
from analyze import centroid, check_shell, depth, nearest, parts
from pad import body


def check():
    p, _, _, f = body()
    check_shell(f)
    tri = p[f]
    np.testing.assert_allclose(centroid(tri)[1][:2], 0, atol=1e-12)
    np.testing.assert_allclose(depth(tri)[::5, ::5], p[:-1, 2].reshape(25, 25) * 1000, atol=1e-8)
    # 200 x 160 x 50 mm box. Orientation is outward, above the datum.
    x, y, z = np.meshgrid([-0.1, 0.1], [-0.08, 0.08], [0.01, 0.06], indexing="ij")
    box = np.stack([x, y, z], -1).reshape(-1, 3)
    f = np.array(
        [
            [0, 1, 3],
            [0, 3, 2],
            [4, 6, 7],
            [4, 7, 5],
            [0, 4, 5],
            [0, 5, 1],
            [2, 3, 7],
            [2, 7, 6],
            [0, 2, 6],
            [0, 6, 4],
            [1, 5, 7],
            [1, 7, 3],
        ]
    )
    check_shell(f)
    tri = box[f]
    np.testing.assert_allclose(centroid(tri)[0] * 1e6, 1600)
    np.testing.assert_allclose(parts(tri, "front"), [400, 400])
    np.testing.assert_allclose(parts(tri + [0, 0.01, 0], "belt"), [600, 400])
    np.testing.assert_allclose(parts(tri, "wrap"), [200, 200])
    grid = depth(tri)
    np.testing.assert_allclose(grid[20:101, 10:111], 60)
    assert np.isnan(grid[:20]).all()
    probe = np.array([[0.01, -0.02, 0.062]])
    for dy in [0.0, 0.03]:
        dist, uv = nearest(probe, tri + [0, dy, 0], tri[:, :, 1] / 1.16)
        np.testing.assert_allclose(dist, 0.002)
        np.testing.assert_allclose(uv, (-0.02 - dy) / 1.16)
    print("Analytic fixtures OK")


if __name__ == "__main__":
    check()
