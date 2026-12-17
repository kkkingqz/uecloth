"""Stock SF7.1 solve with a prescribed rigid tool instead of a garment."""

import sys
from pathlib import Path

import hou
import numpy as np
from model import read

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "StandingGravity"))
from experiment import code, geometry, node, run


class Trial:
    # 2 s under gravity, 1 s approach, 0.5 s hold, 1 s withdrawal, 1 s recovery.
    steps = 330

    def __init__(self, name):
        self.body, self.mode = name.split("_")
        self.d = read(self.body)
        self.folder = Path.cwd().parent / self.body

    def skin(self, rig):
        np.testing.assert_array_equal(self.d["faces"], rig["faces"])
        return {"mobility": rig["mobility"], "faces": rig["faces"], "vertices_cm": self.d["vertices_cm"]}

    def tool(self, shape):
        plate = shape == "plate"
        height = self.d["bust_z"] * 10 if plate else self.d["waist_z"] * 10 - 15
        radius = 43.0
        width = 122 if plate else 92
        if plate:
            section = np.array([[-28, -42], [0, -42], [0, 42], [-28, 42]], float)
        else:
            u = np.arange(64) * (2 * np.pi / 64)
            section = np.stack([radius * (np.cos(u) - 1), radius * np.sin(u)], axis=1)
        n = len(section)
        verts = np.array([[x, y, z + height] for x in [-width, width] for y, z in section])
        tris = []
        for i in range(n):
            j = (i + 1) % n
            tris.extend([[i, j, n + j], [n + j, n + i, i]])
        for j in range(1, n - 1):
            tris.extend([[0, j + 1, j], [n, n + j, n + j + 1]])
        tri = np.array(tris, "i")
        assert np.linalg.det(verts[tri]).sum() > 0

        def front(p):
            x, y, z = p.T
            ok = (abs(x) < width + 10) & (abs(z - height) < radius + 8)
            correction = (
                0 if plate else radius - np.sqrt(np.maximum(radius**2 - (z[ok] - height) ** 2, 0))
            )
            return (y[ok] + correction).min()

        target = front(np.load(self.folder / "Collider.npz")["v"]) - 3.0
        start = front(self.d["vertices_cm"] * 10) - 12.0
        if self.mode == "final":
            target = min(target, start + 45)
        assert start < target
        print(shape, "tool face mm", start, target, flush=True)

        def at(t):
            u = np.clip(min((t - 120) / 60, (270 - t) / 60), 0.0, 1.0)
            offset = start + (target - start) * u * u * (3 - 2 * u)
            return ((verts + [0.0, offset, 0.0])[:, [0, 2, 1]] * [0.001, 0.001, -0.001]).astype("f")

        path = np.array([at(t) for t in range(self.steps + 1)])
        np.savez(
            shape + ".npz",
            v=path[:, :, [0, 2, 1]] * [1000, -1000, 1000],
            f=tri,
            height=height,
            start=start,
            target=target,
        )
        setattr(hou.session, shape, geometry(at(0), tri, np.zeros(len(verts), bool)))
        setattr(hou.session, shape + "_at", at)
        return code(
            shape,
            f"""
g.merge(hou.session.{shape})
g.setPointFloatAttribValuesFromString('P',hou.session.{shape}_at(hou.frame()-1).tobytes())
""",
        )

    def colliders(self):
        base = node("file", "core", {"file": str(self.folder / "Collider.bgeo.sc")})
        if self.mode == "final":
            reserve = np.load(self.folder / "Reserve.npz")
            points = (reserve["v"][:, [0, 2, 1]] * [0.001, 0.001, -0.001]).astype("f")
            hou.session.limit = geometry(points, reserve["f"], np.zeros(len(points), bool))
            base = code("fit_core", "g.merge(hou.session.limit)")
        tools = ["plate", "roller"] if self.mode in ("both", "final") else [self.mode]
        return node("merge", "press", inputs=[(base, 0)] + [(self.tool(k), 0) for k in tools])


if __name__ == "__main__":
    run("strong_dense", Trial(sys.argv[1]))
