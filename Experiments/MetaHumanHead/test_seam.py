"""Check neck_seam.fit on stand-in heads cut from Anny itself.

Usage: test_seam.py RIG_NPZ OUT_DIR

Without a MetaHuman head in this container, the head is replaced by Anny's own
head, cut by a tilted plane low on the neck (between the neck01 and neck02 joints), where a MetaHuman head mesh ends, subdivided once
(so its border has a different vertex count and does not follow Anny's edges),
widened and shifted a little. The body must be fitted to that border without
touching the head. This checks the geometry code, not MetaHuman data.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import meshtools as mt  # noqa: E402
import neck_seam  # noqa: E402


def subdivide(v, f):
    edges = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
    uniq, inv = np.unique(edges, axis=0, return_inverse=True)
    mid = len(v) + inv.reshape(3, -1).T
    v2 = np.concatenate([v, v[uniq].mean(1)])
    a, b, c = f.T
    ab, bc, ca = mid.T
    f2 = np.concatenate([np.stack(x, 1) for x in ([a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca])])
    return v2, f2


def rot_x(deg):
    t = np.radians(deg)
    return np.array([[1, 0, 0], [0, np.cos(t), -np.sin(t)], [0, np.sin(t), np.cos(t)]])


def stand_in_head(body_v, body_f, joints, tilt_deg, widen, shift_m):
    point = (joints["neck01"] + joints["neck02"]) / 2
    normal = rot_x(tilt_deg) @ np.array([0., 0., 1.])
    # Exact plane cut, like the clean neck edge loop of a MetaHuman head.
    phi = -((body_v - point) @ normal)
    phi[np.abs(phi) < .0015] = -.0015
    hv, hf, *_ = neck_seam._clip(body_v, body_f, phi, np.zeros((len(body_f), 3, 2)))
    labels = mt.components(len(hv), hf)
    hv, hf, _ = mt.compact(hv, hf, labels[hf[:, 0]] == np.bincount(labels).argmax())
    hv, hf = subdivide(hv, hf)
    axis_point = np.array([point[0], point[1], 0.])
    radial = hv - axis_point
    radial[:, 2] = 0
    return hv + (widen - 1) * radial + shift_m, hf


def main(rig, out):
    out.mkdir(parents=True, exist_ok=True)
    data = np.load(rig)
    labels = list(data["bone_labels"])
    heads = data["bone_heads_m"]
    joints = {k: heads[labels.index(k)] for k in ("neck01", "neck02", "neck03", "head")}
    body_v = data["vertices_m"][data["body_vertices"]]
    body_f = data["body_faces"]
    cases = {
        "level": (0., 1.00, [0., 0., 0.]),
        "tilt_front_down_12deg_wider_3pct": (-12., 1.03, [0., -.0015, 0.]),
        "tilt_back_down_15deg_narrower_2pct": (15., .98, [.001, .002, -.002]),
    }
    reports = {}
    for name, (tilt, widen, shift) in cases.items():
        hv, hf = stand_in_head(body_v, body_f, joints, tilt, widen, np.array(shift))
        frozen = hv.copy()
        result = neck_seam.fit(body_v, body_f, hv, hf)
        assert np.array_equal(frozen, hv), "head changed"
        rep = result["report"]
        reports[name] = rep
        print(name, json.dumps(rep), flush=True)
        mt.write_obj(out / f"{name}_body.obj", result["vertices"], result["faces"], result["normals"], scale=100.)
        mt.write_obj(out / f"{name}_head.obj", hv, hf, scale=100.)
        assert rep["border_position_error_mm"] < 1e-6 and rep["open_borders_after"] == 1, rep
        assert rep["flipped_triangles"] == 0, rep
        assert np.allclose(result["src_w"].sum(1), 1), "source weights"
        loop, = mt.boundary_loops(result["faces"])
        assert sorted(loop) == sorted(result["border_vertices"]), "body border is not the copied head border"
    (out / "seam-test.json").write_text(json.dumps(reports, indent=2) + "\n")



if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
