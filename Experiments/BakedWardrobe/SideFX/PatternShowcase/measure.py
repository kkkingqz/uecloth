"""Bake the technical exterior from joint solver output and audit the rendered triangles."""

import csv, json, sys
from pathlib import Path
import numpy as np
from place import audit

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "RepeatedMotion"))
from joints import bake_arms
from tracks import rig


def check(directory):
    path = Path(directory)
    poses = np.load(path / "targets.npz")
    p, index = poses["p"], poses["index"]
    control = np.load(path / "free/trajectory.npz")
    ids, free = control["ids"], control["x"]
    cfg = json.load(open("preset.json"))
    assert cfg["knee"] and cfg["cap"] and cfg["limit"] == 6
    assert len(free) == len(index)
    names = json.load(open(path / "clips.json"))
    keys = np.full(len(index), "settle", dtype="U24")
    for key, (j, length) in names.items():
        keys[j : j + length] = key
    normals = np.zeros((p.shape[1], 3))
    f = rig["faces"]
    xyz = rig["vertices_cm"][f]
    cross = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    for corner in range(3):
        np.add.at(normals, f[:, corner], cross)
    normals /= np.maximum(1e-9, np.linalg.norm(normals, axis=1, keepdims=True))
    assert np.median(((rig["vertices_cm"] - rig["vertices_cm"].mean(0)) * normals).sum(1)) > 0
    for name in sys.argv[2:]:
        src = path / name
        pattern = np.load(name + ".npz")
        assert json.load(open(src / "exit.json"))["exit"] == 0
        a = json.load(open(src / "audit.json"))
        assert a["counts"]["pressure"] == 1 and a["settings"]["solve"]["doselfcollisions"] == 1
        data = np.load(src / "trajectory.npz")
        np.testing.assert_array_equal(data["ids"], ids)
        np.testing.assert_array_equal(data["mass"], control["mass"])
        assert np.allclose(control["stiffness"], data["stiffness"])
        x = data["x"]
        assert len(x) == len(index) and np.isfinite(x).all()
        cloth = np.ascontiguousarray(x[:, free.shape[1] :])
        assert cloth.shape[1:] == pattern["start"].shape
        np.testing.assert_allclose(cloth[0], pattern["start"], atol=1e-7)
        body = np.lib.format.open_memmap(
            src / "body.npy", "w+", dtype="f", shape=(len(x), p.shape[1], 3)
        )
        np.save(src / "cloth.npy", cloth)
        edges = pattern["edges"]
        rest = pattern["rest"]
        rows = []
        for j in range(0, len(x), 18):
            sl = slice(j, j + 18)
            v = p[index[sl]]
            delta = (x[sl, : len(ids)] - v[:, ids]) * 1000
            v[:, ids] += bake_arms(ids, delta, cfg["limit"]) / 1000
            body[sl] = v
            hits = audit(v * 1000, f, cloth[sl] * 1000, pattern["f"])
            diff = (x[sl, : len(ids)] - free[sl, : len(ids)]) * 1000
            length = np.linalg.norm(diff, axis=2)
            ratio = np.linalg.norm(cloth[sl, edges[:, 0]] - cloth[sl, edges[:, 1]], axis=2) / rest
            for t, row in enumerate(hits):
                k = j + t
                # Rest-world directions are only valid in the initial stand.
                inward = -(normals[ids] * diff[t]).sum(1) if k <= 120 else None
                rows.append(
                    dict(
                        frame=k,
                        clip=keys[k],
                        pairs=row[0],
                        self_pairs=row[1],
                        body_delta_mm=length[t].max(),
                        body_delta_rms_mm=np.sqrt(np.mean(length[t] ** 2)),
                        inward_mm="" if inward is None else inward.max(),
                        stretch99=np.percentile(ratio[t], 99),
                        stretch_max=ratio[t].max(),
                        hem_mm=cloth[k, :, 2].min() * 1000,
                    )
                )
        body.flush()
        with (src / "measured.csv").open("w") as stream:
            wr = csv.DictWriter(stream, fieldnames=list(rows[0]))
            wr.writeheader()
            wr.writerows(rows)
        print(src, rows[120], flush=True)


if __name__ == "__main__":
    check(sys.argv[1])
