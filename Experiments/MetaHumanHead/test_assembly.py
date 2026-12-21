"""Check assemble.build with a stand-in head on Anny.

Usage: test_assembly.py RIG_NPZ OUT_DIR

The stand-in head (see test_seam.py) is moved into another frame, as if it came
back from Unreal through FBX at 100x scale and turned 90 degrees, and gets a
made-up MetaHuman neck skeleton and skin weights. Checks:
- the head lands back on Anny's neck (alignment search);
- the head is never changed;
- the body's neck border is the head border, position for position;
- in a bent pose of neck_01, neck_02 and head the two borders still coincide,
  because the body border carries the head's own weights;
- weights sum to one, no weight on removed Anny bones, at most 8 influences.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import assemble  # noqa: E402
import meshtools as mt  # noqa: E402
from test_seam import stand_in_head  # noqa: E402


def rot(axis, deg):
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
    return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                     [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def main(rig_path, out):
    out.mkdir(parents=True, exist_ok=True)
    rig = dict(np.load(rig_path))
    labels = list(rig["bone_labels"])
    rest = rig["rest_bone_poses_m"]
    joints_anny = {k: rest[labels.index(k)][:3, 3] for k in ("neck01", "neck02", "neck03", "head")}
    body_v = rig["vertices_m"][rig["body_vertices"]]
    hv, hf = stand_in_head(body_v, rig["body_faces"], joints_anny, -10., 1.02, np.array([0., -.001, 0.]))
    mh = {"neck_01": rest[labels.index("neck01")].copy(), "neck_02": rest[labels.index("neck03")].copy(),
          "head": rest[labels.index("head")].copy(), "spine_05": rest[labels.index("spine01")].copy()}
    mh["neck_01"][:3, 3] += [0, .002, .006]
    mh["spine_05"][:3, 3] += [0, 0, .01]
    mh["neck_02"][:3, :3] = mh["neck_02"][:3, :3] @ rot([1, 0, 0], 8)
    lengths = {"neck_01": .04, "neck_02": .05, "head": .1, "spine_05": .12}
    # Made-up head weights: by height between the MetaHuman joints.
    z = hv[:, 2]
    z1, z2, z3 = (mh[n][:3, 3][2] for n in ("neck_01", "neck_02", "head"))
    weights_by_name = []
    for zz in z:
        a = np.clip((zz - z1) / (z2 - z1), 0, 1)
        b = np.clip((zz - z2) / (z3 - z2), 0, 1)
        row = {"neck_01": (1 - a) * .8, "spine_05": (1 - a) * .2, "neck_02": a * (1 - b), "head": a * b}
        weights_by_name.append({k: w for k, w in row.items() if w > 1e-9})
    # Pretend the head came back through Unreal and FBX: centimetres, turned 90 degrees.
    fake = np.eye(4)
    fake[:3, :3] = 100 * rot([0, 0, 1], 90)
    fake[:3, 3] = 100 * rot([0, 0, 1], 90) @ rig["floor_offset_m"]
    imported_v = assemble.transform(fake, hv)
    imported_joints = {n: (fake @ m, lengths[n] * 100) for n, m in mh.items()}
    frozen = imported_v.copy()
    result = assemble.build(rig, imported_v, hf, imported_joints, weights_by_name)
    assert np.array_equal(frozen, imported_v), "head changed"
    rep = result["report"]
    back = assemble.transform(result["head_matrix"], imported_v)
    rep["alignment_error_mm"] = round(float(np.abs(back - hv).max()) * 1000, 6)
    names, parents = result["names"], result["parents"]
    rest_new = result["matrices"]
    # Anny's own neck bones are gone ("head" is now the MetaHuman bone of that name).
    used = set(names[i] for i in np.unique(result["indices"][result["weights"] > 0]))
    assert not (set(rep["skeleton"]["removed"]) - {"head"}) & used, used
    assert names.count("head") == 1 and result["kind"][names.index("head")] == "metahuman"
    assert np.allclose(result["weights"].sum(1), 1) and (result["weights"] > 0).sum(1).max() <= 8
    border, head_border = result["border"], result["head_border"]
    assert np.array_equal(result["vertices"][border], result["head_vertices"][head_border])
    # Pose: bend the neck forward and turn the head.
    posed = assemble.pose(names, parents, rest_new, {
        "neck_01": rot([1, 0, 0], 12), "neck_02": rot([1, 0, 0], 15), "head": rot([0, 1, 0], 25)})
    body_posed = assemble.skin(result["vertices"], result["indices"], result["weights"], rest_new, posed)
    hi = np.array([[names.index(n) for n in row] + [0] * (4 - len(row)) for row in weights_by_name])
    hw = np.array([list(row.values()) + [0] * (4 - len(row)) for row in weights_by_name])
    head_posed = assemble.skin(hv, hi, hw, rest_new, posed)
    gap = np.linalg.norm(body_posed[border] - head_posed[head_border], axis=1)
    moved = np.linalg.norm(head_posed[head_border] - hv[head_border], axis=1)
    rep["posed_border_gap_mm"] = round(float(gap.max()) * 1000, 6)
    rep["posed_border_moved_mm"] = round(float(moved.max()) * 1000, 2)
    tri_before = mt.face_normals(result["vertices"], result["faces"])
    tri_after = mt.face_normals(body_posed, result["faces"])
    rep["posed_flipped_triangles"] = int(((tri_before * tri_after).sum(1) < 0).sum())
    print(json.dumps(rep, indent=1))
    assert rep["alignment_error_mm"] < 1e-3 and rep["posed_border_gap_mm"] < 1e-3, rep
    mt.write_obj(out / "assembled_body_posed.obj", body_posed, result["faces"], scale=100.)
    mt.write_obj(out / "head_posed.obj", head_posed, hf, scale=100.)
    (out / "assembly-test.json").write_text(json.dumps(rep, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
