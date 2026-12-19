"""Render five independent full-body solves in synchrony. No filtering, interpolation or mesh offsets."""

import json, sys
from pathlib import Path

import bpy
import numpy as np

bpy.ops.wm.read_factory_settings(use_empty=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical_view import surface, paint, rect, mesh, label

args = sys.argv[sys.argv.index("--") + 1 :]
layout = "--layout" in args
block = Path(args[0])
rig = np.load("rig.npz")
rest = rig["vertices_cm"] * 0.01
s = bpy.context.scene
s.render.engine = "CYCLES"
pref = bpy.context.preferences.addons["cycles"].preferences
pref.compute_device_type = "OPTIX"
pref.refresh_devices()
for device in pref.devices:
    device.use = device.type == "OPTIX"
assert any(d.use for d in pref.devices)
s.cycles.device = "GPU"
s.cycles.samples = 4
s.cycles.max_bounces = 1
s.cycles.use_denoising = False
s.render.use_persistent_data = True
s.render.fps = 60
s.render.resolution_x = 3600
s.render.resolution_y = 1440
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.image_settings.color_mode = "RGB"
s.render.image_settings.compression = 12
s.view_settings.view_transform = "Standard"
s.world = bpy.data.worlds.new("Dark")
s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.013, 0.024, 0.041, 1)
bpy.ops.object.camera_add(location=(0, -8, 0), rotation=(np.pi / 2, 0, 0))
s.camera = bpy.context.object
s.camera.data.type = "ORTHO"
s.camera.data.ortho_scale = 6.0
dark = paint("Bar", (0.006, 0.012, 0.021))
line = paint("Guide", (0.043, 0.075, 0.109))
text = paint("Light", (0.9, 0.96, 1.0))
muted = paint("Faded", (0.39, 0.53, 0.68))
mint = paint("Highlight", (0.19, 0.88, 0.74))
rect("Header", -3, 1.034, 6, 0.17, dark)
rect("Status", -3, -1.20, 6, 0.165, dark)
for j in range(5):
    rect("Measure", -3, -0.926 + j * 0.45, 6, 0.0016, line, 2.0)
timeline = rect("Time", 0, -1.199, 1, 0.008, mint)
timeline.location.x = -3
phase = label("", -2.925, -1.112, 0.070, text, True)
label("Anny S     /     SF7    +    Vellum", -0.07, -1.112, 0.057, muted, False, "CENTER")
counter = label("", 2.925, -1.112, 0.056, text, False, "RIGHT")
figures = []
items = [
    ("W09", "Спортивный топ", (0.055, 0.59, 0.51)),
    ("W21", "Майка-борцовка", (0.93, 0.315, 0.079)),
    ("W30", "Платье-трапеция", (0.43, 0.29, 0.96)),
    ("W44", "Юбка из рибаны", (0.92, 0.16, 0.34)),
    ("W49", "Джинсовая юбка", (0.11, 0.41, 0.91)),
]
suit = surface("Technical", (0.055, 0.187, 0.28), False, False)
for j, (name, title, color) in enumerate(items):
    x = 1.20 * (j - 2)
    if j:
        rect("Divider", x - 0.601, -1.035, 0.002, 2.069, line, 1.8)
    pattern = np.load(name + ".npz")
    a = mesh("Anny " + name, rest, rig["faces"], suit, rest)
    # The technical shader's cloth trim follows the upper edge.
    start = pattern["start"]
    attr = start.copy()
    attr[:, 2] = 0.20 + 0.76 * (start[:, 2] - start[:, 2].min()) / np.ptp(start[:, 2])
    attr[:, 0] = 1
    b = mesh(name, start, pattern["f"], surface(name, color, False, True), attr)
    for obj in (a, b):
        obj.location = (x, 0, -0.926 - rest[:, 2].min())
    accent = paint("Key " + name, color)
    rect("Color", x - 0.532, 1.083, 0.011, 0.068, accent, -3.1)
    label(title, x - 0.49, 1.118, 0.063, text, True)
    label(name + "  ·  L", x + 0.532, 1.118, 0.048, muted, False, "RIGHT")
    values = (
        ()
        if layout
        else tuple(np.load(block / name / (k + ".npy"), mmap_mode="r") for k in ("body", "cloth"))
    )
    figures.append(((a, b), values))

motions = {
    "stand": ("Стойка", -0.46),
    "walk": ("Ходьба", -0.46),
    "wide_step": ("Широкий шаг", -1.18),
    "leg_out": ("Отведение ноги", -0.28),
    "elbow": ("Сгибание руки", -0.85),
    "arms_up": ("Подъём рук", -0.78),
    "bend": ("Наклон вперёд", 1.05),
    "bend_arms": ("Наклон с подъёмом рук", 2.24),
    "sit": ("Посадка", -1.29),
    "squat": ("Приседание", -2.27),
    "turn": ("Поворот корпуса", -0.43),
    "rapid_squats": ("Быстрые приседания", -0.85),
    "reversals": ("Резкие развороты", -0.45),
}
# Same fixed framing for all five figures in each shot, including outstretched hands.
center_shift = dict(
    stand=0.10,
    walk=0.11,
    wide_step=0.18,
    leg_out=-0.035,
    elbow=0.13,
    arms_up=0.17,
    bend=-0.14,
    bend_arms=-0.23,
    sit=0.02,
    squat=0.06,
    turn=0,
    rapid_squats=0.07,
    reversals=0,
)
index = []
for name, (start, count) in json.load(open(block / "clips.json")).items():
    title, angle = motions[name]
    index.extend((i + start, title, angle, i, count, center_shift[name]) for i in range(count))
seen = set()


def update(scene, *_):
    k = scene.frame_current
    if not 1 <= k <= len(index):
        return
    frame, title, angle, i, count, dx = index[k - 1]
    phase.body = title
    counter.body = f"60 Гц      /      {i + 1:03}  из  {count:03}"
    timeline.scale.x = 6 * (i + 1) / count
    for col, (objs, values) in enumerate(figures):
        for obj in objs:
            obj.location.x = 1.20 * (col - 2) + dx
            obj.rotation_euler.z = angle
        for obj, path in zip(objs, values):
            obj.data.vertices.foreach_set("co", path[frame].ravel())
            obj.data.update()
    seen.add(k)


bpy.app.handlers.frame_change_pre.append(update)
s.frame_start, s.frame_end = 1, len(index)
if layout or "--test" in args:
    for i in [1] if layout else map(int, args[args.index("--test") + 1 :]):
        s.frame_set(i)
        s.render.filepath = str(Path.cwd() / block / f"check_{i}.png")
        bpy.ops.render.render(write_still=True)
else:
    s.render.filepath = str(Path.cwd() / block / "frames") + "/"
    s.render.use_overwrite = False
    bpy.ops.render.render(animation=True)
    assert all((block / "frames" / f"{i:04d}.png").is_file() for i in range(1, len(index) + 1))
    print("Recorded", len(index), len(seen), flush=True)
