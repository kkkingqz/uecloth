"""Local technical preview. Two evaluated ABC caches, the matching P1 colliders."""

import sys
from pathlib import Path

import bpy
import numpy as np

root = Path.cwd()
src = Path(sys.argv[sys.argv.index("--") + 1])
resolution = "--resolution" in sys.argv
compact = "--compact" in sys.argv
prefix = "compact-" if compact else ""
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine = "CYCLES"
s.cycles.samples = 8
s.cycles.use_denoising = False
s.render.fps = 60
s.render.resolution_x = 2160 if resolution else 1440
s.render.resolution_y = 640
s.render.resolution_percentage = 100
s.view_settings.view_transform = "Standard"
s.world = bpy.data.worlds.new("Backdrop")
s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.009, 0.017, 0.032, 1)
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Ortho"))
s.collection.objects.link(cam)
s.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 3.24 if resolution else 2.16
cam.location = (0, -3, 0.305)
cam.rotation_euler = (np.pi / 2, 0, 0)


def shade(name, color, lit=True):
    mat = bpy.data.materials.new(name)
    tree = mat.node_tree
    tree.nodes.clear()

    def node(kind, *args, **kw):
        n = tree.nodes.new("ShaderNode" + kind)
        for k, v in kw.items():
            setattr(n, k, v)
        for socket, v in zip(n.inputs, args):
            if isinstance(v, bpy.types.NodeSocket):
                tree.links.new(v, socket)
            else:
                socket.default_value = v
        return n.outputs

    power = 1
    if lit:
        normal = node("NewGeometry")["Normal"]
        dot = node("VectorMath", normal, (-0.55, -0.60, 0.58), operation="DOT_PRODUCT")["Value"]
        power = node("Math", dot, 0.75, 0.33, operation="MULTIPLY_ADD", use_clamp=True)[0]
        ao = node("AmbientOcclusion", (1, 1, 1, 1), 0.036, samples=4)["AO"]
        ao = node("Math", ao, 0.72, 0.28, operation="MULTIPLY_ADD")[0]
        power = node("Math", power, ao, operation="MULTIPLY")[0]
    node("OutputMaterial", node("Emission", color, power)[0])
    return mat


def label(text, x, y, color, size=0.042):
    bpy.ops.object.text_add(location=(x, -2.1, y), rotation=cam.rotation_euler)
    data = bpy.context.object.data
    data.body = text
    data.align_x = "CENTER"
    data.align_y = "CENTER"
    data.size = size
    data.materials.append(shade(text, color, False))


panel = shade("Panel", (0.004, 0.009, 0.018, 1), False)
dividers = [-0.54, 0.54] if resolution else [0]
for x, z, w, h in [(0, 0.73, 2.2, 0.2), (0, -0.11, 2.2, 0.19)] + [
    (u, 0.3, 0.009, 0.7) for u in dividers
]:
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x, -2, z), rotation=cam.rotation_euler)
    plane = bpy.context.object
    plane.scale = (3.3 if resolution and w > 2 else w, h, 1)
    plane.data.materials.append(panel)
skin = shade("Collider", (0.32, 0.38, 0.49, 1))
bodies = []
cases = [("S", -0.54, (0.04, 0.71, 0.86, 1)), ("B", 0.54, (1, 0.415, 0.093, 1))]
if resolution:
    cases = [
        ("original", -1.08, (0.04, 0.71, 0.86, 1)),
        ("dense", 0.0, (1, 0.415, 0.093, 1)),
        ("reduced", 1.08, (0.35, 0.8, 0.48, 1)),
    ]
    captions = {
        "original": "SF4   /   1 615",
        "dense": "SF5   /   6 263",
        "reduced": "SF5   /   6 263  >  1 615",
    }
if compact:
    cases = [("dense", -0.54, (1, 0.415, 0.093, 1)), ("retained", 0.54, (1, 0.415, 0.093, 1))]
    count = len(np.load(root / "retained/mapping.npz")["ids"])
    captions = {"dense": "SF5   /   6 263", "retained": f"SF5   /   {count:,}".replace(",", " ")}
for k, offset, col in cases:
    inp = np.load(src / ("S" if resolution or compact else k) / "input.npz")
    if k in ("reduced", "retained"):
        raw = (np.load(root / k / "shirt_cm.npy") * 0.01).astype("f")
        reduced = bpy.data.meshes.new(k)
        faces = np.load(root / "retained/patterns/G1.npz")["faces"] if compact else inp["tri"]
        reduced.from_pydata(raw[0].tolist(), [], faces.tolist())
        reduced.polygons.foreach_set("use_smooth", np.ones(len(reduced.polygons), dtype=bool))
        obj = bpy.data.objects.new("Reduced Tee", reduced)
        s.collection.objects.link(obj)
    else:
        path = root / k / "tee.abc"
        assert bpy.ops.wm.alembic_import(
            filepath=str(path), scale=1.0, as_background_job=False, set_frame_range=True
        ) == {"FINISHED"}
        obj = bpy.context.selected_objects[0]
        assert Path(bpy.path.abspath(obj.modifiers[0].cache_file.filepath)).samefile(path)
    obj.location.x = offset
    obj.data.materials.clear()
    obj.data.materials.append(shade("Tee " + k, col))
    poses = inp["body"].astype("f")
    mesh = bpy.data.meshes.new(k)
    mesh.from_pydata(poses[0].tolist(), [], inp["faces"].tolist())
    mesh.materials.append(skin)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
    body = bpy.data.objects.new(k, mesh)
    s.collection.objects.link(body)
    body.location.x = offset
    bodies.append((mesh, poses))
    label(captions[k] if resolution or compact else "ANNY   /   " + k, offset, 0.704, col, 0.054)


def pose(scene, *_):
    if resolution or compact:
        reduced.vertices.foreach_set("co", raw[scene.frame_current - 1].ravel())
        reduced.update()
    for mesh, poses in bodies:
        mesh.vertices.foreach_set("co", poses[max(0, scene.frame_current - 31)].ravel())
        mesh.update()


bpy.app.handlers.frame_change_pre.append(pose)
label(
    "TRP    /    SF5           +           ANNY S    /    TEE-A01      /      VELLUM CLOTH           +           60 Hz"
    if resolution or compact
    else "TRP    /    SF4           +           TEE-A01      /      VELLUM CLOTH           +           60 Hz",
    0,
    -0.09,
    (0.56, 0.65, 0.8, 1),
    0.035,
)
assert (s.frame_start, s.frame_end) == (1, 211)
for frame in (31, 121, 154, 211):
    s.frame_set(frame)
    s.render.filepath = str(root / f"{prefix}frame-{frame:03d}.png")
    bpy.ops.render.render(write_still=True)
if "--stills" not in sys.argv:
    s.render.image_settings.media_type = "VIDEO"
    s.render.image_settings.file_format = "FFMPEG"
    s.render.ffmpeg.format = "MPEG4"
    s.render.ffmpeg.codec = "H264"
    s.render.ffmpeg.constant_rate_factor = "HIGH"
    s.render.filepath = str(root / (prefix + "comparison.mp4"))
    bpy.ops.render.render(animation=True)
    clip = bpy.data.movieclips.load(s.render.filepath)
    assert (
        tuple(clip.size) == (s.render.resolution_x, 640)
        and clip.frame_duration == 211
        and clip.fps == 60
    )
