"""Undressed hull estimates and actual material loop during the short trial."""

import csv, sys
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull


def girth(edges, z):
    a, b = edges[:, 0], edges[:, 1]
    mask = (a[:, 2] <= z) != (b[:, 2] <= z)
    a, b = a[mask], b[mask]
    p = a + (b - a) * ((z - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
    return ConvexHull(p[:, :2]).area


def sections(path):
    result = []
    for key in "BST":
        root = path / key
        rig = np.load(root / "rig.npz")
        v = rig["vertices_cm"] * 10
        ids = rig["indices"][np.arange(len(v)), np.argmax(rig["weights"], axis=1)]
        region = (
            np.char.startswith(rig["labels"][ids], "spine")
            | np.char.startswith(rig["labels"][ids], "pelvis")
            | np.char.startswith(rig["labels"][ids], "upperleg")
        )
        f = rig["faces"]
        t = f[region[f].all(axis=1)]
        idx = t[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        edges = v[idx]
        waist = 10 * rig["waist_z"]
        hip = 10 * rig["hips_z"]
        max_path = max(girth(edges, h) for h in np.linspace(hip - 65, waist, 61))
        for code in ("W44", "W49"):
            g = np.load(root / (code + ".npz"))
            m = g["panel"] == "waistband"
            ids = np.unique(g["labels"][m])
            uv = g["uv"]
            span = np.ptp(uv[m, 0])
            top = m & (uv[:, 1] == uv[m, 1].min())
            loop = g["labels"][top][uv[top, 0].argsort()]
            assert loop[0] == loop[-1] and len(loop) > 2
            folder = root / "block2" / code
            x = np.load(folder / "cloth.npy", mmap_mode="r")
            z = np.median(x[:121, ids, 2], axis=1) * 1000
            rim = x[:121, loop] * 1000
            length = np.linalg.norm(np.diff(rim, axis=1), axis=2).sum(axis=1)
            # The moving edge can be tilted. Compare a horizontal section only as context.
            j = np.abs(np.median(rim[:, :, 2], axis=1) - hip).argmin()
            skin = np.load(folder / "body.npy", mmap_mode="r")
            near = girth(skin[j, idx] * 1000, hip)
            result.append(
                [
                    key,
                    code,
                    *[
                        round(float(x), 2)
                        for x in (
                            span,
                            girth(edges, waist),
                            girth(edges, hip),
                            max_path,
                            waist,
                            hip,
                            z[0],
                            z[120],
                            length[34],
                            length[120],
                            j,
                            length[j],
                            rim[j, :, 2].min(),
                            rim[j, :, 2].max(),
                            near,
                        )
                    ],
                ]
            )
    with (path / "sections.csv").open("w") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow(
            "body item flat_belt_mm waist_hull_mm hip_hull_mm max_hull_mm waist_z_mm hip_z_mm belt_before_mm belt_settled_mm rim_34_mm rim_120_mm nearest_frame rim_mm rim_low_z_mm rim_high_z_mm dressed_hip_hull_mm".split()
        )
        w.writerows(result)


if __name__ == "__main__":
    sections(Path(sys.argv[1]))
