"""Render unmodified 60 Hz samples. No pose interpolation, contact correction or overlays."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

src, mode, view, *flags = sys.argv[sys.argv.index("--") + 1 :]
root = Path.cwd()
base = root / (mode + "-" + view)
yaw, span, height = {
    "front": (0, 2.94, 0.514),
    "detail": (0.85, 2.12, 0.38),
    "back": (np.pi, 2.94, 0.514),
}[view]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 6
scene.cycles.use_denoising = False
scene.render.use_persistent_data = True
scene.render.fps = 60
scene.render.resolution_x = 1920
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "Standard"
scene.frame_start, scene.frame_end = 1, 211
scene.world = bpy.data.worlds.new("Studio")
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.063, 0.083, 0.125, 1)
bpy.ops.object.camera_add(location=(0, -3, height), rotation=(np.pi / 2, 0, 0))
cam = bpy.context.object
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = span


def shade(name, color):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    tree = m.node_tree
    tree.nodes.clear()

    def node(kind, *args, **kw):
        n = tree.nodes.new("ShaderNode" + kind)
        for key, v in kw.items():
            setattr(n, key, v)
        for port, v in zip(n.inputs, args):
            if isinstance(v, bpy.types.NodeSocket):
                tree.links.new(v, port)
            else:
                port.default_value = v
        return n.outputs

    normal = node("NewGeometry")["Normal"]
    dot = node("VectorMath", normal, (-0.56, -0.57, 0.60), operation="DOT_PRODUCT")["Value"]
    power = node("Math", dot, 0.74, 0.36, operation="MULTIPLY_ADD", use_clamp=True)[0]
    ao = node("AmbientOcclusion", (1, 1, 1, 1), 0.032, samples=4)["AO"]
    shade = node("Math", ao, 0.75, 0.25, operation="MULTIPLY_ADD")[0]
    power = node("Math", power, shade, operation="MULTIPLY")[0]
    node("OutputMaterial", node("Emission", (*color, 1.0), power)[0])
    return m


skin = shade("Body", (0.42, 0.50, 0.62))
objects = []
pair = "--compare-s" in flags
for k, side, col in [("S", -1, (0.03, 0.63, 0.68)), ("B", 1, (0.96, 0.345, 0.10))]:
    d = root / (k + "_" + mode)
    inputs = Path(src) / k
    if pair:
        assert mode in ("grip", "slick", "grip_torso")
        j = flags.index("--compare-s")
        if side < 0:
            d = Path(flags[j + 1]) / ("S_" + mode.removesuffix("_torso"))
            inputs = Path(flags[j + 2]) / "S"
            k = "S_original"
        else:
            d = root / ("S_" + mode)
            inputs = Path(src) / "S"
            k = "S_modified"
    srcdata = np.load(inputs / "input.npz")
    poses = srcdata["body"][np.maximum(0, np.arange(211) - 30)].astype("f")
    if mode == "grip_torso" and "--static" in flags:
        assert pair and "--stills" in flags
        poses = poses[:1]
        if side > 0:
            poses[0] = srcdata["preload_m"]
        shirt = srcdata["start"][None]
    elif mode == "SF4":
        old = Path(flags[flags.index("--previous") + 1])
        shirt = (np.load(old / k / "shirt_cm.npy") * 0.01).astype("f")
    else:
        r = np.load(d / "trajectory.npz")
        poses[:, r["ids"]] = r["skin"]
        shirt = r["shirt"]
    tri = srcdata["tri"]
    assert len(shirt) == len(poses) == (1 if "--static" in flags else 211) and shirt.shape[1] == 1615
    group = []
    for name, points, faces, mat in [
        (k, poses, srcdata["faces"], skin),
        (k + "_Tee", shirt, tri, shade(k + " tee", col)),
    ]:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points[0].tolist(), [], faces.tolist())
        mesh.materials.append(mat)
        mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), dtype=bool))
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        obj.location.x = side * span / 4 - (0.075 * np.sin(yaw))
        obj.rotation_euler.z = yaw
        group.append((obj, np.ascontiguousarray(points, dtype="f"), faces))
    objects.append(group)


def pose(s, *args):
    i = s.frame_current - 1
    for group in objects:
        for obj, p, _ in group:
            obj.data.vertices.foreach_set("co", p[i].ravel())
            obj.data.update()


bpy.app.handlers.frame_change_pre.append(pose)
if "--check" in flags:
    report = {}
    for group in objects:
        hits = []
        for i in range(len(group[0][1])):
            scene.frame_set(i + 1)
            trees = []
            for obj, p, f in group:
                evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
                q = np.empty_like(p[i])
                evaluated.vertices.foreach_get("co", q.ravel())
                ix = np.empty(f.shape, "i")
                evaluated.loops.foreach_get("vertex_index", ix.ravel())
                np.testing.assert_array_equal(q, p[i])
                np.testing.assert_array_equal(ix, f)
                trees.append(BVHTree.FromPolygons(q.tolist(), ix.tolist(), all_triangles=True))
            if trees[0].overlap(trees[1]):
                hits.append(i)
        report[group[0][0].name] = hits
    (root / (mode + "-blender.json")).write_text(json.dumps(report))

for frame in [1] if "--static" in flags else [31, 121, 166, 211]:
    scene.frame_set(frame)
    scene.render.filepath = f"{base}-{frame:03}.png"
    bpy.ops.render.render(write_still=True)
if "--stills" not in flags:
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
    scene.render.filepath = str(base) + ".mp4"
    bpy.ops.render.render(animation=True)
    clip = bpy.data.movieclips.load(scene.render.filepath)
    print("checked", clip.frame_duration, clip.fps, tuple(clip.size))
    assert (tuple(clip.size), clip.frame_duration, clip.fps) == ((1920, 720), 211, 60)
