"""Blender: headless Anny body that fits a MetaHuman head, with the head's neck bones.

Run with Blender 4.2 or newer (tested API calls only, not run in this
container: there is no Blender here):

  blender -b -P Experiments/MetaHumanHead/blender_assemble.py -- \
      --rig Anny_A_rig.npz --head Head_LOD0.fbx --out OUT_DIR [--cut-below-mm 4] [--falloff-mm 30]
      [--head-matrix 16 numbers, row-major, head file -> Anny frame]

--rig   from Automation/anny-metahuman.sh (the same profile the MetaHuman body was conformed to).
--head  the MetaHuman head (face) skeletal mesh LOD0 exported from Unreal to FBX.
        OBJ or glTF also work for the geometry, but then the skeleton and weights
        are missing and only the seam is written (no FBX for Unreal).

The head is only read. Written to OUT_DIR:
  Anny_Body_MHNeck.fbx   headless Anny with the fitted neck, Anny skeleton with
                         neck_01/neck_02/head (and helpers) from the head; for Unreal
  Anny_Body_MHNeck.blend the same scene plus the head, for inspection
  preview_body.obj, preview_head.obj   both in the Anny frame, centimetres
  assembly.json          alignment, seam and skeleton report
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).parent))
import assemble  # noqa: E402
import meshtools as mt  # noqa: E402

NECK = {"neck_01", "neck_02", "head"}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--rig", required=True, type=Path)
    p.add_argument("--head", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--cut-below-mm", type=float, default=4.)
    p.add_argument("--falloff-mm", type=float, default=30.)
    p.add_argument("--head-matrix", type=float, nargs=16)
    return p.parse_args(argv)


def import_head(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    suffix = path.suffix.lower()
    if suffix == ".fbx":
        # Defaults on purpose: the export below uses the same bone axes, so the
        # MetaHuman neck joints go back to Unreal with their own orientation.
        bpy.ops.import_scene.fbx(filepath=str(path), use_manual_orientation=False,
                                 automatic_bone_orientation=False, primary_bone_axis="Y",
                                 secondary_bone_axis="X", ignore_leaf_bones=False)
    elif suffix == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif suffix in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        raise ValueError(f"Unsupported head file {path}")
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    obj = max(meshes, key=lambda o: len(o.data.vertices))
    mesh = obj.data
    mesh.calc_loop_triangles()
    world = np.array(obj.matrix_world)
    co = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    v = co.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
    tri = np.empty(len(mesh.loop_triangles) * 3, int)
    mesh.loop_triangles.foreach_get("vertices", tri)
    f = tri.reshape(-1, 3)
    groups = [g.name for g in obj.vertex_groups]
    weights = [{groups[g.group]: g.weight for g in vert.groups if g.weight > 0} for vert in mesh.vertices]
    arm = next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object), obj.parent)
    joints = {}
    if arm is not None and arm.type == "ARMATURE":
        aw = arm.matrix_world
        scale = float(np.mean(aw.to_scale()))
        for bone in arm.data.bones:
            joints[bone.name] = (np.array(aw @ bone.matrix_local), bone.length * scale)
    return obj, v, f, weights, joints


def head_inputs(v, f, weights, joints):
    """Head skin only, and the non-facial joints the neck border is skinned to."""
    sv, sf, original = assemble.head_skin(v, f)
    skin_weights = [weights[i] for i in original]
    import neck_seam
    loop, _ = neck_seam.neck_border(sv, sf)
    used = set(NECK)
    for i in loop:
        used.update(skin_weights[i])
    facial = sorted(n for n in used if n.upper().startswith("FACIAL"))
    used = {n for n in used if n in joints and not n.upper().startswith("FACIAL")}
    missing = NECK - set(joints)
    if missing:
        raise ValueError(f"The head skeleton has no {sorted(missing)}: export the face skeletal mesh with its skeleton")
    return sv, sf, skin_weights, {n: joints[n] for n in used}, facial


def to_head_frame(result):
    """Body, normals and bones from the Anny frame into the head file's own frame,
    so that in Unreal the body sits exactly where the head is."""
    inv = np.linalg.inv(result["head_matrix"])
    rot = inv[:3, :3] / np.linalg.norm(inv[:3, 0])
    out = dict(result)
    out["vertices"] = assemble.transform(inv, result["vertices"])
    out["normals"] = result["normals"] @ rot.T
    out["matrices"] = np.array([assemble.transform_joint(inv, m) for m in result["matrices"]])
    out["lengths"] = result["lengths"] * np.linalg.norm(inv[:3, 0])
    return out


def build_body(result, name="Anny_Body_MHNeck"):
    v, f = result["vertices"], result["faces"]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(v.tolist(), [], f.tolist())
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", result["uv_corners"].reshape(-1))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    mesh.normals_split_custom_set_from_vertices(result["normals"].tolist())
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    # Unreal skips an armature object named "Armature" instead of adding a root bone.
    data = bpy.data.armatures.new("Armature")
    arm = bpy.data.objects.new("Armature", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    bones = []
    for n, m, length in zip(result["names"], result["matrices"], result["lengths"]):
        eb = data.edit_bones.new(n)
        eb.head, eb.tail = (0, 0, 0), (0, max(length, .005), 0)
        eb.matrix = Matrix(m.tolist())
        bones.append(eb)
    for eb, p in zip(bones, result["parents"]):
        if p >= 0:
            eb.parent = bones[p]
            eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    groups = [obj.vertex_groups.new(name=n) for n in result["names"]]
    for vi, (row_i, row_w) in enumerate(zip(result["indices"], result["weights"])):
        for i, w in zip(row_i, row_w):
            if w > 0:
                groups[i].add([vi], float(w), "REPLACE")
    obj.parent = arm
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    return obj, arm


def joint_check(arm, joints):
    """Rest transforms of the shared neck bones in the new armature against the head's."""
    out = {}
    for n in sorted(joints):
        want = joints[n][0]
        have = np.array(arm.matrix_world @ arm.data.bones[n].matrix_local)
        rot = want[:3, :3].T @ have[:3, :3]
        angle = np.degrees(np.arccos(np.clip((np.trace(rot) - 1) / 2, -1, 1)))
        out[n] = dict(position_mm=round(float(np.linalg.norm(want[:3, 3] - have[:3, 3])) * 1000, 4),
                      rotation_deg=round(float(angle), 4))
    return out


def main():
    a = args()
    a.out.mkdir(parents=True, exist_ok=True)
    rig = dict(np.load(a.rig))
    head_obj, v, f, weights, joints = import_head(a.head)
    sv, sf, skin_weights, used_joints, facial = head_inputs(v, f, weights, joints)
    matrix = None if a.head_matrix is None else np.array(a.head_matrix).reshape(4, 4)
    result = assemble.build(rig, sv, sf, used_joints, skin_weights, head_matrix=matrix,
                            cut_below_m=a.cut_below_mm / 1000, falloff_m=a.falloff_mm / 1000)
    report = result["report"]
    report["head_border_facial_joints"] = facial
    mt.write_obj(a.out / "preview_body.obj", result["vertices"], result["faces"], result["normals"], scale=100.)
    mt.write_obj(a.out / "preview_head.obj", result["head_vertices"], sf, scale=100.)
    # The body goes out in the head file's frame; the head stays exactly as imported.
    body, arm = build_body(to_head_frame(result))
    report["neck_joint_check"] = joint_check(arm, used_joints)
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / "Anny_Body_MHNeck.blend"))
    if joints:
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.export_scene.fbx(filepath=str(a.out / "Anny_Body_MHNeck.fbx"), use_selection=True,
                                 object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
                                 primary_bone_axis="Y", secondary_bone_axis="X", bake_anim=False,
                                 mesh_smooth_type="FACE", use_armature_deform_only=False,
                                 apply_unit_scale=True, global_scale=1.0)
    (a.out / "assembly.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report["seam"]), flush=True)


if __name__ == "__main__":
    main()
