"""Check neckline_check.py on a made-up run: Anny A as the skin in another frame
(centimetres, turned), and a collar band 2 mm outside Anny's neck and upper chest.

Usage: test_neckline.py RIG_NPZ ASSEMBLY_DIR OUT_DIR
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import meshtools as mt  # noqa: E402
import neckline_check as nc  # noqa: E402


def main(rig_path, assembly, out):
    out.mkdir(parents=True, exist_ok=True)
    rig = dict(np.load(rig_path))
    v, f = rig["vertices_m"] * 100, rig["faces"]
    labels = list(rig["bone_labels"])
    heads = rig["bone_heads_m"] * 100
    z_low, z_high = heads[labels.index("spine01")][2], heads[labels.index("neck02")][2]
    n = mt.vertex_normals(v, f)
    band = np.flatnonzero((v[:, 2] > z_low) & (v[:, 2] < z_high) & (np.hypot(v[:, 0], v[:, 1] - heads[labels.index("neck01")][1]) < 12))
    garment = v[band] + .2 * n[band]
    turn = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], float)
    study = lambda x: x @ turn.T + [10., -5., 90.]  # noqa: E731
    run = out / "run"
    run.mkdir(exist_ok=True)
    with (run / "whole.bin").open("wb") as fh:
        np.array([len(v), len(f)], "<i4").tofile(fh)
        np.column_stack([study(v), np.zeros(len(v))]).astype("<f4").tofile(fh)
        f.astype("<i4").tofile(fh)
        np.array([len(garment), 0], "<i4").tofile(fh)
    np.concatenate([study(v), study(garment)]).astype("<f4").tofile(run / "belt.raw")
    rest, tri, frames, count = nc.read_run(run, "belt.raw")
    frame = np.asarray(frames[-1], float)
    body_v, body_f = mt.read_obj(assembly / "preview_body.obj")
    head_v, head_f = mt.read_obj(assembly / "preview_head.obj")
    report = nc.check(rest, tri, frame[:count], frame[count:], rig, body_v, body_f, head_v, head_f)
    print(json.dumps(report, indent=1))
    (out / "neckline-test.json").write_text(json.dumps(report, indent=2) + "\n")
    assert report["alignment"]["max_fit_mm"] < .01
    anny = report["anny_in_run"]
    assert anny["inside"] == 0 and anny["within_3mm"] > 0, anny


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:4]))
