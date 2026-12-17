"""Store Vellum caches as shape keys and re-check the reopened, evaluated meshes."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

root = Path.cwd()
cases = sys.argv[sys.argv.index("--") + 1 :]
pad = cases[0].startswith(("belt", "wrap", "front"))
moving = pad and "moving" in cases[0]
frames = 331 if moving else 253 if pad else 165
pitch = 0.39 if pad else 0.29
stem = ("motion" if moving else "compression") if pad else "hemisphere"
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.fps = 60
s.frame_start = 1
s.frame_end = frames
s.render.engine = "CYCLES"
s.cycles.samples = 8
s.render.resolution_x = 540 * len(cases)
s.render.resolution_y = 880
s.render.resolution_percentage = 100
s.view_settings.view_transform = "Standard"
s.world = bpy.data.worlds.new("Studio")
s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.18, 0.22, 0.32, 1)
bpy.ops.object.camera_add(location=(0, -1, 0), rotation=(np.pi / 2, 0, 0))
camera = bpy.context.object
s.camera = camera
camera.data.type = "ORTHO"
camera.data.ortho_scale = pitch * len(cases)
bpy.ops.object.light_add(type="SUN", rotation=(0.9, -0.35, 0))
bpy.context.object.data.energy = 3.2


def mat(name, color):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    shader = m.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = 0.65
    return m


soft = mat("Pressure", (0.09, 0.57, 0.49))
fabric = mat("Cloth", (0.05, 0.19, 0.79))
line = mat("Reference row", (0.95, 0.55, 0.08))
base = mat("Support", (0.12, 0.18, 0.29))
white = mat("Letters", (0.94, 0.95, 1.0))


def meshes(case):
    r = np.load(root / case / "trajectory.npz")
    xyz = r["positions"][:, :, [0, 2, 1]] * [1, -1, 1]
    return [
        (case, xyz[:, r["surface"]], r["faces"]),
        (case + "_strip", xyz[:, int(r["nskin"]) :], r["tri"]),
    ]


for k, case in enumerate(cases):
    dx = (k - (len(cases) - 1) / 2) * pitch
    for j, (name, p, faces) in enumerate(meshes(case)):
        me = bpy.data.meshes.new(name)
        me.from_pydata(p[0].tolist(), [], faces.tolist())
        me.materials.append(fabric if j else soft)
        me.materials.append(line)
        for poly in me.polygons:
            poly.use_smooth = True
            if abs(poly.center.z) < (0.007 if j else 0.006):
                poly.material_index = 1
        ob = bpy.data.objects.new(name, me)
        s.collection.objects.link(ob)
        ob.location = (dx - 0.034, 0, 0)
        ob.rotation_euler.z = 1.02
        ob.shape_key_add(name="Initial")
        for i, frame in enumerate(p[1:], 1):
            key = ob.shape_key_add(name=str(i), from_mix=False)
            key.data.foreach_set("co", np.ascontiguousarray(frame, dtype="f").ravel())
            for f, val in [(i, 0.0), (i + 1, 1.0), (i + 2, 0.0)]:
                key.value = val
                key.keyframe_insert(data_path="value", frame=f)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(dx - 0.039, 0.003, 0), rotation=(0, 0, 1.02))
    ob = bpy.context.object
    ob.dimensions = (0.24, 0.008, 0.24) if pad else (0.174, 0.009, 0.174)
    ob.data.materials.append(base)
    bpy.ops.object.text_add(location=(dx, -0.22, -0.25 if pad else -0.193), rotation=(np.pi / 2, 0, 0))
    label = bpy.context.object
    label.data.align_x = "CENTER"
    label.data.size = 0.015
    label.data.body = (
        {"belt": "BELT", "wrap": "FULL COVER", "front": "FRONT ONLY"}[case.split("_")[0]]
        if pad and not moving
        else (
            "NO FRICTION"
            if "slick" in case
            else "8   /   0.1"
            if "grip" in case
            else "2   /   0.9    6 STEPS"
            if "fine" in case
            else "2   /   0.9    3 STEPS"
        )
        if pad
        else {
            "yield_none": "NO FRICTION",
            "flex": "THRESHOLD   2",
            "yielding": "THRESHOLD   8",
            "yield_weight": "THRESHOLD   8   +   GRAVITY",
        }[case]
    )
    label.data.materials.append(white)
markers = [
    (37, "Settled"),
    (61, "Grip"),
    (73, "Slip"),
    (97, "Hold"),
    (115, "Lift off"),
    (139, "Recovery"),
]
if pad:
    markers = [(43, "Gravity"), (85, "Partial load"), (127, "Full load"), (187, "Held")]
    markers += (
        [(247, "End of pull"), (265, "Release"), (295, "Recovery")] if moving else [(217, "Recovery")]
    )
for f, name in markers:
    s.timeline_markers.new(name, frame=f)
s.frame_set(187 if pad else 37)
file = str(root / (stem + ".blend"))
bpy.ops.wm.save_as_mainfile(filepath=file)
bpy.ops.wm.open_mainfile(filepath=file)
s = bpy.context.scene
stats = {}
for case in cases:
    geo = meshes(case)
    error = 0.0
    hits = []
    for i in range(frames):
        s.frame_set(i + 1)
        trees = []
        for name, x, faces in geo:
            m = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            p = np.empty(x.shape[1:], dtype="f")
            m.vertices.foreach_get("co", p.ravel())
            ix = np.empty(faces.shape, dtype="i")
            m.loops.foreach_get("vertex_index", ix.ravel())
            np.testing.assert_array_equal(faces, ix)
            error = max(error, float(np.linalg.norm(p - x[i], axis=1).max()) * 1000)
            trees.append(BVHTree.FromPolygons(p.tolist(), ix.tolist(), all_triangles=True))
        hits.append(len(trees[0].overlap(trees[1])))
    assert error < 0.001
    stats[case] = {"frames": len(hits), "max_mm": error, "intersections": sum(v > 0 for v in hits)}
(root / (stem + "-blender.json" if pad else "blender.json")).write_text(
    json.dumps(stats, indent=2) + "\n"
)
s.frame_set((222 if moving else 187) if pad else 85)
s.render.filepath = str(root / (stem + "-geometry.png" if pad else "geometry.png"))
bpy.ops.render.render(write_still=True)
