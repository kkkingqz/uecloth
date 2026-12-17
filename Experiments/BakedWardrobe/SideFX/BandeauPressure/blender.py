"""Reopen the pressure-shell and garment caches, then render an oblique engineering view."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

root = Path.cwd()
args = sys.argv[sys.argv.index("--") + 1 :]
data = np.load(args[0])
cases = args[1:]
labels = {
    "zoned": "SIDE SEAMS",
    "top_zoned": "UPPER SUPPORT",
    "top_firm_heavy": "MOBILE CORE",
    "sling_firm_mass_floating": "LOWER SUPPORT",
    "sling_firm_mass_grip": "LOWER SUPPORT",
    "sling_firm_mass_shallow": "LOWER SUPPORT",
}
prefix = ""
if "top_firm_mass_grip" in cases:
    prefix = "friction-"
    labels["top_firm_heavy"] = labels["top_firm_mass_grip"] = "UPPER SUPPORT"
frames = 133
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.frame_start = 1
s.frame_end = frames
s.render.fps = 60
s.render.engine = "CYCLES"
s.cycles.samples = 10
s.cycles.use_denoising = False
s.render.resolution_percentage = 100
s.render.resolution_x = 500 * len(cases)
s.render.resolution_y = 600
s.view_settings.view_transform = "Standard"
s.world = bpy.data.worlds.new("Backdrop")
s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.008, 0.016, 0.033, 1)
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Lens"))
s.collection.objects.link(cam)
s.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 0.44 * len(cases)
cam.location = (0, -1.0, 0.34)
cam.rotation_euler = (Vector((0, 0, 0.25)) - cam.location).to_track_quat("-Z", "Y").to_euler()


def material(name, color, lit=True):
    m = bpy.data.materials.new(name)
    tree = m.node_tree
    tree.nodes.clear()
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs[0].default_value = (*color, 1)
    tree.links.new(emission.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    if lit:
        dot = tree.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.inputs[1].default_value = (-0.48, -0.71, 0.51)
        tree.links.new(tree.nodes.new("ShaderNodeNewGeometry").outputs["Normal"], dot.inputs[0])
        shade = tree.nodes.new("ShaderNodeMath")
        shade.operation = "MULTIPLY_ADD"
        shade.inputs[1].default_value = 0.68
        shade.inputs[2].default_value = 0.4
        shade.use_clamp = True
        tree.links.new(dot.outputs["Value"], shade.inputs[0])
        tree.links.new(shade.outputs[0], emission.inputs[1])
    return m


def cache(name, x, tri, mat, offset):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(x[0].tolist(), [], tri.tolist())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(tri), dtype=bool))
    ob = bpy.data.objects.new(name, mesh)
    s.collection.objects.link(ob)
    ob.location = (offset, 0.065, 0)
    ob.rotation_euler.z = -0.5
    mesh.materials.append(mat)
    ob.shape_key_add(name="Start")
    for i in range(1, len(x)):
        key = ob.shape_key_add(name=str(i), from_mix=False)
        key.data.foreach_set("co", np.ascontiguousarray(x[i]).ravel())
        for j, v in [(i, 0.0), (i + 1, 1.0), (i + 2, 0.0)]:
            key.value = v
            key.keyframe_insert(data_path="value", frame=j)


def parts(case):
    r = np.load(root / case / "trajectory.npz")
    p = data["body"][0]
    f = data["faces"]
    t = p[f].mean(1)
    keep = (abs(t[:, 0]) < 0.168) & (abs(t[:, 2] - 0.25) < 0.175)
    ids, ix = np.unique(f[keep], return_inverse=True)
    mask = np.isin(ids, r["ids"])
    assert mask.sum() == len(r["ids"])
    x = r["positions"].astype("f")
    body = np.tile(p[ids].astype("f"), (frames, 1, 1))
    body[:, mask] = x[:, : mask.sum()]
    return [(case, body, ix.reshape(-1, 3)), (case + "_band", x[:, mask.sum() + 1 :], r["tri"])]


teal = material("Surface", (0.21, 0.65, 0.67))
orange = material("Fabric", (0.95, 0.34, 0.07))
label = material("Labels", (0.8, 0.88, 1), False)
# Trim the scan boundaries in camera space without modifying the collision meshes.
backdrop = material("Crop", (0.008, 0.016, 0.033), False)
for z in [-0.253, 0.253]:
    bpy.ops.mesh.primitive_plane_add(
        size=2,
        location=Vector((0, 0, 0.25)) + cam.rotation_euler.to_matrix() @ Vector((0, z, 0.27)),
        rotation=cam.rotation_euler,
    )
    border = bpy.context.object
    border.scale = (1, 0.102, 1)
    border.data.materials.append(backdrop)
info = ["SIDE SEAMS ONLY", "4 TOP POINTS", "4 TOP POINTS", "4 TOP + 4 LOWER POINTS"]
if prefix:
    info = ["FRICTION   /   0.30", "FRICTION   /   0.95"] * 2
for i, case in enumerate(cases):
    offset = (i - (len(cases) - 1) * 0.5) * 0.44
    for (name, x, tri), mat in zip(parts(case), [teal, orange]):
        cache(name, x, tri, mat, offset)
    for z, text in [(0.205, labels[case]), (-0.198, info[i])]:
        bpy.ops.object.text_add(
            location=Vector((0, 0, 0.25)) + cam.rotation_euler.to_matrix() @ Vector((offset, z, 0.31)),
            rotation=cam.rotation_euler,
        )
        o = bpy.context.object
        o.data.body = text
        o.data.align_x = o.data.align_y = "CENTER"
        o.data.size = 0.024 if z > 0 else 0.017
        o.data.materials.append(label)
s.frame_set(1)
file = str(root / (prefix + "bandeau.blend"))
bpy.ops.wm.save_as_mainfile(filepath=file)
bpy.ops.wm.open_mainfile(filepath=file)
s = bpy.context.scene
stats = {}
for case in cases:
    geo = parts(case)
    error = 0.0
    hits = []
    for i in range(frames):
        s.frame_set(i + 1)
        trees = []
        for name, x, f in geo:
            m = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            p = np.empty(x.shape[1:], dtype="f")
            m.vertices.foreach_get("co", p.ravel())
            ix = np.empty(f.shape, dtype="i")
            m.loops.foreach_get("vertex_index", ix.ravel())
            np.testing.assert_array_equal(f, ix)
            error = max(error, float(np.linalg.norm(p - x[i], axis=1).max()) * 1000)
            trees.append(BVHTree.FromPolygons(p.tolist(), f.tolist(), all_triangles=True))
        hits.append(len(trees[0].overlap(trees[1])))
    assert error < 0.001
    stats[case] = {"frames": frames, "max_mm": error, "intersections": sum(h > 0 for h in hits)}
(root / (prefix + "blender.json")).write_text(json.dumps(stats, indent=2) + "\n")
for i in [31, 59, 105]:
    s.frame_set(i)
    s.render.filepath = str(root / f"{prefix}bandeau-{i}.png")
    bpy.ops.render.render(write_still=True)
s.render.image_settings.media_type = "VIDEO"
s.render.image_settings.file_format = "FFMPEG"
s.render.ffmpeg.format = "MPEG4"
s.render.ffmpeg.codec = "H264"
s.render.ffmpeg.constant_rate_factor = "HIGH"
s.render.filepath = str(root / (prefix + "bandeau.mp4"))
bpy.ops.render.render(animation=True)
clip = bpy.data.movieclips.load(s.render.filepath)
assert clip.frame_duration == frames and clip.fps == 60
