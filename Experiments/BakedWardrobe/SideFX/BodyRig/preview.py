"""False-colour technical plate, no skin material and no added motion."""

from pathlib import Path

import bpy
import numpy as np

root = Path.cwd()
rig = np.load(root / "rig.npz")
core = np.load(root / "smooth" / "stand_core.npz")
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 18
scene.cycles.use_denoising = False
scene.render.resolution_x = 1920
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "Standard"
scene.world = bpy.data.worlds.new("Studio")
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.007, 0.014, 0.03, 1)
bpy.ops.object.camera_add(location=(0, -4, 0), rotation=(np.pi / 2, 0, 0))
scene.camera = bpy.context.object
scene.camera.data.type = "ORTHO"
scene.camera.data.ortho_scale = 3.6


def shade(name, color):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (1.0, 1.0, 1.0, 1.0)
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
    rgb = node("VertexColor", layer_name="mobility")["Color"] if color is None else (*color, 1.0)
    node("OutputMaterial", node("Emission", rgb, power)[0])
    return m


def mesh(name, v, f, x, mat):
    g = bpy.data.meshes.new(name)
    g.from_pydata((v * 0.01).tolist(), [], f)
    g.polygons.foreach_set("use_smooth", np.ones(len(g.polygons), dtype=bool))
    g.materials.append(mat)
    ob = bpy.data.objects.new(name, g)
    scene.collection.objects.link(ob)
    ob.location = (x, 0, 0.045)
    return ob


stops = np.array(
    [[0.10, 0.17, 0.28], [0.05, 0.39, 0.75], [0.025, 0.83, 0.73], [1.0, 0.72, 0.08], [1.0, 0.17, 0.045]]
)


def rgb(u):
    return np.stack([np.interp(u, np.linspace(0, 1, 5), v) for v in stops.T], axis=-1)


field = shade("Mobility", None)
for x in [-1.15, 1.15]:
    ob = mesh("Anny_S", rig["vertices_cm"], rig["faces"].tolist(), x, field)
    if x > 0:
        ob.rotation_euler.z = np.pi
    attr = ob.data.color_attributes.new(name="mobility", type="FLOAT_COLOR", domain="POINT")
    attr.data.foreach_set(
        "color",
        np.column_stack((rgb(rig["mobility"]), np.ones(len(rig["mobility"])))).astype("f").ravel(),
    )
mesh(
    "Hard core",
    core["v"],
    core["f3"].tolist() + core["f4"].tolist(),
    0,
    shade("SDF", (0.36, 0.62, 0.78)),
)


def flat(color):
    m = bpy.data.materials.new("ink")
    t = m.node_tree
    n = t.nodes.new("ShaderNodeEmission")
    n.inputs[0].default_value = (*color, 1.0)
    t.links.new(n.outputs[0], t.nodes["Material Output"].inputs[0])
    return m


ink = flat((0.81, 0.91, 1.0))
accent = flat((0.15, 0.78, 0.78))
font = bpy.data.fonts.load("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def label(text, x, z, size, mat=ink):
    bpy.ops.object.text_add(location=(x, -0.85, z), rotation=(np.pi / 2, 0, 0))
    ob = bpy.context.object
    d = ob.data
    d.body = text
    d.align_x = "CENTER"
    d.align_y = "CENTER"
    d.font = font
    d.size = size
    d.materials.append(mat)


label("SF7.0    /    ANNY S     •     Карта подвижности и внутренний ограничитель", 0, 1.02, 0.087)
for x, name in [(-1.15, "Вид спереди"), (0, "Ограничитель и скелет"), (1.15, "Вид сзади")]:
    label(name, x, 0.886, 0.063, accent)
curve = bpy.data.curves.new("Skeleton", "CURVE")
curve.dimensions = "3D"
curve.bevel_depth = 0.0025
curve.bevel_resolution = 2
curve.materials.append(ink)
joints = core["joints"] * 0.01
for i, j in enumerate(rig["parents"]):
    if j < 0:
        continue
    line = curve.splines.new("POLY")
    line.points.add(1)
    for pt, pos in zip(line.points, joints[[i, j]]):
        pt.co = (pos[0], -0.6, pos[2] + 0.045, 1)
scene.collection.objects.link(bpy.data.objects.new("Skeleton", curve))
for i in range(41):
    bpy.ops.mesh.primitive_plane_add(
        size=0.032, location=((i - 20) * 0.031, -0.7, -0.9), rotation=(np.pi / 2, 0, 0)
    )
    bpy.context.object.data.materials.append(flat(rgb(i / 40)))
label("0    Закреплено", -1.13, -0.9, 0.067)
label("Высокая подвижность    1", 1.15, -0.9, 0.067)
label("Стойка P0    /    Начальные веса зон    /    Гравитация и инерция отключены", 0, -1.036, 0.052)
scene.render.filepath = str(root / "SF7_0_Anny_S.png")
bpy.ops.render.render(write_still=True)

# Only the view changes. Do not interpolate between P0 motion clips.
bpy.data.objects["Skeleton"].hide_render = True
for ob in scene.objects:
    if ob.type == "FONT":
        ob.data.body = {
            "Вид спереди": "Подвижность",
            "Вид сзади": "Обратная сторона",
            "Ограничитель и скелет": "Внутренняя поверхность",
        }.get(ob.data.body, ob.data.body)
models = [o for o in scene.objects if o.type == "MESH" and len(o.data.vertices) > 100]
assert len(models) == 3


def spin(s, *args):
    for model in models:
        model.rotation_euler.z = np.pi * (model.location.x > 0) + (s.frame_current - 1) * np.pi / 60


bpy.app.handlers.frame_change_pre.append(spin)
scene.render.use_persistent_data = True
scene.cycles.samples = 3
scene.render.resolution_x = 1280
scene.render.resolution_y = 800
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, 120
scene.render.image_settings.media_type = "VIDEO"
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
scene.render.filepath = str(root / "SF7_0_Anny_S.mp4")
bpy.ops.render.render(animation=True)
clip = bpy.data.movieclips.load(scene.render.filepath)
print("video", clip.frame_duration, clip.fps, tuple(clip.size))
assert (clip.frame_duration, clip.fps, tuple(clip.size)) == (120, 24, (1280, 800))
