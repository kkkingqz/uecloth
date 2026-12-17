"""Scientific plate of the collision meshes and a time-sampled section of Vellum data."""

import os
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import read

root = Path.cwd()
src = Path(os.environ["SF70"])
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


scene.camera.data.ortho_scale = 4.8
scene.render.resolution_y = 940
objs = []
for i, (body, title) in enumerate(
    [("old", "S   /   SF7.0"), ("S", "S   /   новая"), ("B", "B   /   новая"), ("T", "T   /   новая")]
):
    if i == 0:
        d = np.load(src / "smooth" / "stand_core.npz")
        v = d["v"]
        faces = d["f3"].tolist() + d["f4"].tolist()
    else:
        d = np.load(body + "/Reserve.npz")
        v = d["v"] * 0.1
        faces = d["f"].tolist()
    x = 1.17 * (i - 1.5)
    ob = mesh(body, v, faces, x, shade(body, (0.62, 0.38, 0.2) if not i else (0.23, 0.61, 0.76)))
    ob.rotation_euler.z = 0.4
    ob.location.z = -0.826 - v[:, 2].min() * 0.01
    label(title, x, -0.957, 0.083)
label("SF7    /    Внутренний ограничитель    •    Одинаковый масштаб", 0, 1.045, 0.098, accent)
label("Слева прежняя поверхность   /   Справа три сетки по 8 500 треугольников", 0, -1.084, 0.055)
scene.render.filepath = str(root / "SF7_Adaptive_Core.png")
bpy.ops.render.render(write_still=True)
for obj in list(scene.objects):
    if obj != scene.camera:
        bpy.data.objects.remove(obj, do_unlink=True)
scene.camera.data.ortho_scale = 3.6
scene.render.resolution_x = 1440
scene.render.resolution_y = 900
scene.render.use_persistent_data = True
scene.cycles.samples = 4


# Each trace is a real intersection with the moving triangles, with no smoothing.
def trace(p, f):
    q = p[f]
    left = q[:, :, 0] < 80
    q = q[left.any(1) & ~left.all(1)]
    b = np.roll(q, -1, axis=1)
    mask = (q[:, :, 0] < 80) != (b[:, :, 0] < 80)
    a, b = q[mask], b[mask]
    t = (80 - a[:, 0]) / (b[:, 0] - a[:, 0])
    seg = (a[:, 1:] + t[:, None] * (b[:, 1:] - a[:, 1:])).reshape(-1, 2, 2)
    z = seg[:, :, 1].mean(1)
    return seg[(z > 18) & (z < 390) & (seg[:, :, 0].mean(1) < -5)]


def line_mesh(name, count, mat):
    g = bpy.data.meshes.new(name)
    g.from_pydata(np.zeros((count * 4, 3)).tolist(), [], np.arange(count * 4).reshape(-1, 4).tolist())
    g.materials.append(mat)
    ob = bpy.data.objects.new(name, g)
    scene.collection.objects.link(ob)
    return g


def draw(g, seg, x, level, width):
    seg = seg * [-0.0038, 0.0038] + [x - 0.522, -0.77]
    d = seg[:, 1] - seg[:, 0]
    u = d / np.maximum(1.0e-10, np.linalg.norm(d, axis=1, keepdims=True)) * width
    n = u[:, ::-1] * [-1, 1]
    a, b = seg[:, 0] - u, seg[:, 1] + u
    out = np.zeros((len(g.vertices), 3), "f")
    xy = np.stack([a + n, b + n, b - n, a - n], axis=1).reshape(-1, 2)
    out[: len(xy), 0] = xy[:, 0]
    out[: len(xy), 2] = xy[:, 1]
    out[:, 1] = level
    g.vertices.foreach_set("co", out.ravel())
    g.update()


fixed = flat((0.16, 0.48, 1.0))
moving = flat((0.12, 0.95, 0.8))
press = flat((1.0, 0.5, 0.1))
original = flat((0.24, 0.3, 0.41))
label("SF7.1.5    /    Сдавливание Anny S    •    Сечение X = 80 мм", -0.4, 1.013, 0.075)
timer = label("", 1.34, 1.013, 0.07, accent)
base = read("S")
tracks = []
for name, x, title in [
    ("S_plate", -1.14, "Плита"),
    ("S_roller", 0, "Валик"),
    ("S_final", 1.14, "Оба инструмента   /   ход 45 мм"),
]:
    label(title, x, 0.85, 0.061)
    rig = np.load("S/" + ("Reserve" if name == "S_final" else "Collider") + ".npz")
    draw(line_mesh("Core", 1024, fixed), trace(rig["v"], rig["f"]), x, 0.03, 0.005)
    sim = np.load(root / name / "trajectory.npz")
    ids = sim["ids"]
    p = base["vertices_cm"] * 10
    frames = sim["x"][:, : len(ids)].astype("d") * 1000
    p[ids] = frames[120]
    draw(line_mesh("Rest", 1024, original), trace(p, base["faces"]), x, 0.01, 0.003)
    tools = []
    for k in ("plate", "roller"):
        path = root / name / (k + ".npz")
        if path.exists():
            t = np.load(path)
            tools.append((line_mesh(k, 256, press), t["v"], t["f"]))
    tracks.append((x, p, frames, ids, line_mesh("Skin", 1024, moving), tools))
for x, k, col in [
    (-1.27, "До нагрузки", original),
    (-0.5, "Опора", fixed),
    (0.22, "Кожа", moving),
    (1.05, "Инструмент", press),
]:
    label("━━", x - 0.20, -0.867, 0.082, col)
    label(k, x + 0.04, -0.867, 0.065)
label(
    "Слева и в центре исходная сетка SDF    •    Справа сетка после проверки движений", 0, -1.028, 0.055
)


def update(s, *args):
    i = 100 + (s.frame_current - 1) * 2
    timer.body = f"{i / 60:.2f} с".replace(".", ",")
    for x, p, frames, ids, g, tools in tracks:
        p[ids] = frames[i]
        draw(g, trace(p, base["faces"]), x, -0.02, 0.005)
        for tool, v, f in tools:
            draw(tool, trace(v[i], f), x, -0.01, 0.004)


bpy.app.handlers.frame_change_pre.append(update)
scene.frame_start = 1
scene.frame_end = 116
scene.frame_set(56)
scene.render.filepath = str(root / "SF7_Adaptive_Pressure.png")
bpy.ops.render.render(write_still=True)
scene.render.fps = 30
scene.render.image_settings.media_type = "VIDEO"
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
scene.render.filepath = str(root / "SF7_Adaptive_Pressure.mp4")
bpy.ops.render.render(animation=True)
clip = bpy.data.movieclips.load(scene.render.filepath)
assert (clip.frame_duration, clip.fps, tuple(clip.size)) == (116, 30, (1440, 900))
print("checked movie", clip.frame_duration, clip.fps)
