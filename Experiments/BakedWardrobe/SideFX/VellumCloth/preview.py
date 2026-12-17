"""Side-by-side presentation from two original, validated 60 Hz Alembic caches."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine = "CYCLES"
s.cycles.device = "CPU"
s.cycles.samples = 24
s.cycles.use_denoising = False
s.render.fps = 60
s.render.fps_base = 1
s.render.resolution_x = 1280
s.render.resolution_y = 640
s.render.resolution_percentage = 100
s.view_settings.view_transform = "Standard"
s.world = bpy.data.worlds.new("Night")
s.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.007, 0.014, 0.029, 1)
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Ortho"))
s.collection.objects.link(cam)
s.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 2.92
delta = Vector((0, -3, 1.03))
cam.location = Vector((0, 0, 0.075)) + delta
cam.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()


def material(name, color, style):
    mat = bpy.data.materials.new(name)
    tree = mat.node_tree
    tree.nodes.clear()

    def node(kind, *args, **kwargs):
        n = tree.nodes.new("ShaderNode" + kind)
        for k, v in kwargs.items():
            setattr(n, k, v)
        for socket, v in zip(n.inputs, args):
            if isinstance(v, bpy.types.NodeSocket):
                tree.links.new(v, socket)
            else:
                socket.default_value = v
        return n.outputs

    strength = 1
    if style != "text":
        dot = node(
            "VectorMath", node("NewGeometry")["Normal"], (-0.44, -0.52, 0.74), operation="DOT_PRODUCT"
        )["Value"]
        strength = node("Math", dot, 0.76, 0.28, operation="MULTIPLY_ADD", use_clamp=True)[0]
        ao = node("AmbientOcclusion", (1, 1, 1, 1), 0.12, samples=3)["AO"]
        strength = node("Math", strength, ao, operation="MULTIPLY")[0]
    if style == "fabric":
        darker = tuple(0.78 * c for c in color[:3]) + (1.0,)
        color = node("TexChecker", node("TexCoord")["UV"], color, darker, 20)["Color"]
    node("OutputMaterial", node("Emission", color, strength)[0])
    return mat


def label(text, x, y, size, color):
    font = bpy.data.curves.new("Caption", type="FONT")
    font.body = text
    font.align_x = "CENTER"
    font.align_y = "CENTER"
    font.size = size
    ob = bpy.data.objects.new(text, font)
    s.collection.objects.link(ob)
    ob.parent = cam
    ob.location = (x, y, -1)
    font.materials.append(material(text, color, "text"))


ball = material("Collider", (0.44, 0.53, 0.66, 1), "ball")
for folder, offset, col, title in [
    ("soft", -0.72, (0.04, 0.71, 0.85, 1), "BEND   0.001"),
    ("stiff", 0.72, (1, 0.43, 0.105, 1), "BEND   1.0"),
]:
    path = Path.cwd() / folder / "cloth.abc"
    assert bpy.ops.wm.alembic_import(
        filepath=str(path), scale=1, as_background_job=False, set_frame_range=True
    ) == {"FINISHED"}
    obj = bpy.context.selected_objects[0]
    assert Path(bpy.path.abspath(obj.modifiers[0].cache_file.filepath)).samefile(path)
    obj.location.x = offset
    obj.data.materials.clear()
    obj.data.materials.append(material(folder, col, "fabric"))
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=80, ring_count=48, radius=0.25, location=(offset, 0, 0)
    )
    sphere = bpy.context.object
    sphere.data.materials.append(ball)
    bpy.ops.object.shade_smooth()
    label(title, offset, 0.623, 0.056, col)
label(
    "TRP     /     SF3       +       VELLUM CLOTH       /       1 m    x    1 m       /       60 Hz",
    0,
    -0.635,
    0.038,
    (0.52, 0.64, 0.8, 1),
)
assert (s.frame_start, s.frame_end) == (1, 100)
for frame in (1, 14, 24, 48, 100):
    s.frame_set(frame)
    s.render.filepath = str(Path.cwd() / f"frame-{frame:03d}.png")
    bpy.ops.render.render(write_still=True)
if "--stills" not in sys.argv:
    s.render.image_settings.media_type = "VIDEO"
    s.render.image_settings.file_format = "FFMPEG"
    s.render.ffmpeg.format = "MPEG4"
    s.render.ffmpeg.codec = "H264"
    s.render.ffmpeg.constant_rate_factor = "HIGH"
    s.render.filepath = str(Path.cwd() / "comparison.mp4")
    bpy.ops.render.render(animation=True)
    clip = bpy.data.movieclips.load(s.render.filepath)
    assert tuple(clip.size) == (1280, 640) and clip.frame_duration == 100 and clip.fps == 60
