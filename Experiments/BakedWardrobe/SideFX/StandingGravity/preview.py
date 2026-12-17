"""Technical 3-way review using the original skin at recorded positions."""

import csv
import os
import sys
from pathlib import Path

import bpy
import numpy as np

root = Path.cwd()
src = Path(os.environ["SF70"])
rig = np.load(src / "rig.npz")
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 14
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
    rgb = node("VertexColor", layer_name="offset")["Color"] if color is None else (*color, 1.0)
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

    return d


review = "--draft" in sys.argv
name_last = "strong_dense"
cases = [
    ("base", "Скелет P0"),
    ("medium", "Умеренная подвижность"),
    (name_last, "Мягкая тяжёлая оболочка"),
]
body = rig["vertices_cm"] * 0.01
field = shade("Travel", None)
models = []
for (name, title), x in zip(cases, [-1.13, 0, 1.13]):
    obj = mesh(name, body * 100, rig["faces"].tolist(), x, field)
    obj.rotation_euler.z = 0.59
    obj.location.x -= 0.026
    g = obj.data
    g.color_attributes.new(name="offset", type="FLOAT_COLOR", domain="POINT")
    label(title, x, 0.89, 0.061, accent)
    readout = label("", x, -0.84, 0.057)
    if name == "base":
        ids = np.array([], dtype=int)
        points = np.empty((121, 0, 3))
        chest = np.zeros(121)
    else:
        out = np.load(root / name / "trajectory.npz")
        ids = out["ids"]
        points = out["x"][:121, : len(ids)].astype(float)
        with open(root / name / "frames.csv") as f:
            chest = np.array([float(row["chest_down_mm"]) for row in csv.DictReader(f)])
    models.append((obj, ids, points, readout, chest))

limit = 12
label("SF7.1    /    ANNY S     •     Усадка под весом", -0.72, 1.026, 0.083)
timer = label("", 1.11, 1.026, 0.067)
for i in range(61):
    bpy.ops.mesh.primitive_plane_add(
        size=0.027, location=((i - 30) * 0.026, -0.7, -0.965), rotation=(np.pi / 2, 0, 0)
    )
    bpy.context.object.data.materials.append(flat(rgb(i / 60)))
label("Смещение от P0     0", -1.23, -0.965, 0.056)
label(f"{limit} мм и больше", 1.22, -0.965, 0.056)
label(
    "Амплитуда 1 к 1    ·    60 отсчётов в секунду    ·    Воспроизведение вдвое медленнее",
    0,
    -1.063,
    0.043,
)


def pose(s, *args):
    i = s.frame_current - 1
    timer.body = f"{i / 60:.2f} с    /    кадр {i:03}".replace(".", ",")
    for obj, ids, points, readout, chest in models:
        v = body.copy()
        v[ids] = points[i]
        u = np.linalg.norm(v - body, axis=1) * 1000 / limit
        colors = np.column_stack([rgb(u), np.ones(len(v))]).astype("f")
        g = obj.data
        g.vertices.foreach_set("co", v.astype("f").ravel())
        g.color_attributes["offset"].data.foreach_set("color", colors.ravel())
        g.update()
        readout.body = f"Грудь вниз    {chest[i]:.2f} мм".replace(".", ",")


bpy.app.handlers.frame_change_pre.append(pose)
scene.frame_start, scene.frame_end = 1, 121
scene.frame_set(121)
base = root / ("draft" if review else "SF7_1_Anny_S")
scene.render.filepath = str(base) + ".png"
bpy.ops.render.render(write_still=True)
if not review:
    scene.render.use_persistent_data = True
    scene.cycles.samples = 4
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 900
    scene.render.fps = 30
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
    scene.render.filepath = str(base) + ".mp4"
    bpy.ops.render.render(animation=True)
    clip = bpy.data.movieclips.load(scene.render.filepath)
    print("video", clip.frame_duration, clip.fps, tuple(clip.size))
    assert (clip.frame_duration, clip.fps, tuple(clip.size)) == (121, 30, (1440, 900))
