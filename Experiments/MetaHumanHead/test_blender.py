"""End-to-end check of blender_assemble.py with Blender's Python module (bpy).

Usage: python test_blender.py RIG_NPZ OUT_DIR   (python with bpy installed, or
       blender -b -P test_blender.py -- RIG_NPZ OUT_DIR)

1. Builds a stand-in "MetaHuman head" FBX: the stand-in head from test_seam.py,
   duplicated vertices along a cut (as Unreal writes them at UV seams), a skeleton
   spine_05 > neck_01 > neck_02 > head > FACIAL_C_Jaw with skin weights, placed
   on the floor like the exported Anny and written at centimetre scale.
2. Runs blender_assemble.py on it.
3. Reads both FBX files back into one scene and compares the neck joints of the
   new body skeleton with those of the head skeleton, and the body's neck border
   with the head border.
"""
import json
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import assemble  # noqa: E402
import neck_seam  # noqa: E402
from test_assembly import rot  # noqa: E402
from test_seam import stand_in_head  # noqa: E402


def make_head(rig, path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    labels = list(rig["bone_labels"])
    rest = rig["rest_bone_poses_m"]
    joints = {k: rest[labels.index(k)][:3, 3] for k in ("neck01", "neck02", "neck03", "head")}
    body_v = rig["vertices_m"][rig["body_vertices"]]
    hv, hf = stand_in_head(body_v, rig["body_faces"], joints, -10., 1.02, np.zeros(3))
    floor = rig["floor_offset_m"]
    hv = hv + floor
    # Split the vertices of the right half (x < 0) from the left along x = 0, like a UV seam.
    seam = np.flatnonzero(np.abs(hv[:, 0]) < 1e-9)
    extra = len(hv) + np.arange(len(seam))
    hv = np.concatenate([hv, hv[seam]])
    right = (hv[hf].mean(1)[:, 0] < 0)
    lookup = dict(zip(seam, extra))
    hf = np.array([[lookup.get(i, i) if r else i for i in tri] for tri, r in zip(hf, right)])
    mh = {"spine_05": rest[labels.index("spine01")].copy(), "neck_01": rest[labels.index("neck01")].copy(),
          "neck_02": rest[labels.index("neck03")].copy(), "head": rest[labels.index("head")].copy()}
    mh["neck_02"][:3, :3] = mh["neck_02"][:3, :3] @ rot([1, 0, 0], 8)
    jaw = mh["head"].copy()
    jaw[:3, 3] += [0, -.03, -.02]
    mh["FACIAL_C_Jaw"] = jaw
    for m in mh.values():
        m[:3, 3] += floor
    parent = {"spine_05": None, "neck_01": "spine_05", "neck_02": "neck_01", "head": "neck_02", "FACIAL_C_Jaw": "head"}
    mesh = bpy.data.meshes.new("Face")
    mesh.from_pydata(hv.tolist(), [], hf.tolist())
    obj = bpy.data.objects.new("Face", mesh)
    data = bpy.data.armatures.new("Face_Skeleton")
    arm = bpy.data.objects.new("Face_Skeleton", data)
    for o in (arm, obj):
        bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = {}
    for n, m in mh.items():
        eb = data.edit_bones.new(n)
        eb.head, eb.tail = (0, 0, 0), (0, .04, 0)
        eb.matrix = Matrix(m.tolist())
        ebs[n] = eb
    for n, p in parent.items():
        if p:
            ebs[n].parent = ebs[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    z = hv[:, 2]
    z1, z2, z3 = (mh[n][2, 3] for n in ("neck_01", "neck_02", "head"))
    groups = {n: obj.vertex_groups.new(name=n) for n in mh}
    for i, zz in enumerate(z):
        a = np.clip((zz - z1) / (z2 - z1), 0, 1)
        b = np.clip((zz - z2) / (z3 - z2), 0, 1)
        row = {"neck_01": (1 - a) * .8, "spine_05": (1 - a) * .2, "neck_02": a * (1 - b),
               "head": a * b * .7, "FACIAL_C_Jaw": a * b * .3}
        for n, w in row.items():
            if w > 1e-6:
                groups[n].add([i], float(w), "REPLACE")
    obj.parent = arm
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    bpy.ops.export_scene.fbx(filepath=str(path), add_leaf_bones=False, global_scale=1.0, apply_unit_scale=True,
                             primary_bone_axis="Y", secondary_bone_axis="X", bake_anim=False)
    return {n: m for n, m in mh.items()}


def bones_world(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(path), automatic_bone_orientation=False, ignore_leaf_bones=False)
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    mesh = max((o for o in bpy.context.scene.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    co = np.array([mesh.matrix_world @ v.co for v in mesh.data.vertices])
    mesh.data.calc_loop_triangles()
    tri = np.array([list(t.vertices) for t in mesh.data.loop_triangles])
    return {b.name: np.array(arm.matrix_world @ b.matrix_local) for b in arm.data.bones}, co, mesh, tri


def main(rig_path, out):
    out.mkdir(parents=True, exist_ok=True)
    rig = dict(np.load(rig_path))
    head_fbx = out / "StandIn_Face.fbx"
    make_head(rig, head_fbx)
    run = subprocess.run([sys.executable, str(HERE / "blender_assemble.py"), "--", "--rig", str(rig_path),
                          "--head", str(head_fbx), "--out", str(out / "assembled")],
                         capture_output=True, text=True)
    (out / "blender_assemble.log").write_text(run.stdout + run.stderr)
    if run.returncode:
        print(run.stdout[-3000:], run.stderr[-3000:])
        raise SystemExit("blender_assemble.py failed")
    report = json.loads((out / "assembled/assembly.json").read_text())
    head_bones, head_co, _, head_tri = bones_world(head_fbx)
    body_bones, body_co, body_mesh, _ = bones_world(out / "assembled/Anny_Body_MHNeck.fbx")
    sv, sf, _ = assemble.head_skin(head_co, head_tri)
    loop, _ = neck_seam.neck_border(sv, sf)
    near = np.array([np.linalg.norm(body_co - p, axis=1).min() for p in sv[loop]])
    report["fbx_head_border_to_body_max_mm"] = round(float(near.max()) * 1000, 4)
    check = {}
    for n in ("spine_05", "neck_01", "neck_02", "head"):
        a, b = head_bones[n], body_bones[n]
        r = a[:3, :3].T @ b[:3, :3]
        check[n] = dict(position_mm=round(float(np.linalg.norm(a[:3, 3] - b[:3, 3])) * 1000, 4),
                        rotation_deg=round(float(np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1)))), 4))
    groups = {g.name for g in body_mesh.vertex_groups}
    report["fbx_roundtrip_joint_check"] = check
    report["fbx_body_vertices"] = len(body_co)
    report["fbx_body_groups_have_metahuman_neck"] = sorted(groups & {"neck_01", "neck_02", "head", "spine_05"})
    report["fbx_body_groups_have_anny_neck"] = sorted(groups & {"neck01", "neck02", "neck03"})
    print(json.dumps({k: report[k] for k in ("alignment", "neck_joint_check", "fbx_roundtrip_joint_check",
                                             "fbx_body_vertices", "fbx_body_groups_have_metahuman_neck",
                                             "fbx_body_groups_have_anny_neck", "head_border_facial_joints",
                                             "fbx_head_border_to_body_max_mm")}, indent=1))
    (out / "blender-test.json").write_text(json.dumps(report, indent=2) + "\n")
    worst = max(max(c["position_mm"] for c in check.values()), 0)
    worst_rot = max(c["rotation_deg"] for c in check.values())
    assert worst < .01 and worst_rot < .1, check
    assert report["fbx_head_border_to_body_max_mm"] < .01, report["fbx_head_border_to_body_max_mm"]


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    main(Path(argv[0]), Path(argv[1]))
