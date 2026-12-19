"""Bake one complete SF7 block. No unloaded trajectory is substituted for a dressed body."""

from pathlib import Path
import csv, json, os, sys
import numpy as np

sf = Path(__file__).resolve().parents[2] / "SideFX"
sys.path[:0] = [str(sf / "PatternShowcase"), str(sf / "RepeatedMotion")]
from place import audit
from joints import bake_arms
from tracks import rig, body_id


def bake(block, code):
    root = Path(block)
    folder = root / code
    assert json.loads((folder / "exit.json").read_text())["exit"] == 0
    check = json.loads((folder / "audit.json").read_text())
    assert check["counts"]["pressure"] == 1 and check["settings"]["solve"]["doselfcollisions"] == 1
    assert str(rig.get("body_id", "S")) == body_id
    cfg = json.loads(Path("preset.json").read_text())
    assert cfg["knee"] and cfg["cap"] and cfg["limit"] == 6
    targets = np.load(root / "targets.npz")
    p, index = targets["p"], targets["index"]
    data = np.load(folder / "trajectory.npz")
    ids, x = data["ids"], data["x"]
    g = np.load(code + ".npz")
    old = np.load(Path(os.environ["S_DATA"]) / (code + ".npz"))
    for key in g.files:
        if key != "start":
            np.testing.assert_array_equal(g[key], old[key])
    assert len(x) == len(index) == check["steps"] + 1 and np.isfinite(x).all()
    assert len(data["mass"]) == len(ids) + 5
    cloth = np.ascontiguousarray(x[:, len(data["mass"]) :])
    np.testing.assert_allclose(cloth[0], g["start"], atol=1e-7)
    assert np.isfinite(cloth).all()
    np.save(folder / "cloth.npy", cloth)
    body = np.lib.format.open_memmap(
        folder / "body.npy", "w+", dtype="f", shape=(len(index), p.shape[1], 3)
    )
    keys = np.full(len(index), "settle", dtype="U24")
    for k, (i, n) in json.loads((root / "clips.json").read_text()).items():
        keys[i : i + n] = k
    a, b = g["edges"].T
    belt = np.unique(g["labels"][g["panel"] == "waistband"])
    rows = []
    for j in range(0, len(x), 18):
        sl = slice(j, j + 18)
        v = p[index[sl]]
        delta = (x[sl, : len(ids)] - v[:, ids]) * 1000
        v[:, ids] += bake_arms(ids, delta, cfg["limit"]) / 1000
        body[sl] = v
        hits = audit(v * 1000, rig["faces"], cloth[sl] * 1000, g["f"])
        ratio = np.linalg.norm(cloth[sl, a] - cloth[sl, b], axis=2) / g["rest"]
        for t, result in enumerate(hits):
            i = j + t
            rows.append(
                dict(
                    frame=i,
                    clip=keys[i],
                    pairs=result[0],
                    self_pairs=result[1],
                    stretch99=round(float(np.percentile(ratio[t], 99)), 5),
                    stretch_max=round(float(ratio[t].max()), 5),
                    min_z_mm=round(float(cloth[i, :, 2].min() * 1000), 2),
                    belt_z_mm=round(float(np.median(cloth[i, belt, 2]) * 1000), 2) if len(belt) else "",
                )
            )
    body.flush()
    with (folder / "measured.csv").open("w") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for i in [120, 141, len(rows) - 1]:
        print(body_id, block, code, rows[i], flush=True)
    print("mobile mass kg", data["mass"].sum(), flush=True)


if __name__ == "__main__":
    bake(*sys.argv[1:])
