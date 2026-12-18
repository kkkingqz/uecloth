"""Two synchronized raw Vellum trajectories, same world scale and ground plane."""

import sys
from pathlib import Path

import bpy
import numpy as np

bpy.ops.wm.read_factory_settings(use_empty=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical_view import label, mesh, paint, rect, surface

test = "--layout" in sys.argv
s = bpy.context.scene
s.render.engine = "CYCLES"
pref = bpy.context.preferences.addons["cycles"].preferences
pref.compute_device_type = "OPTIX"
pref.refresh_devices()
for device in pref.devices:
    device.use = device.type == "OPTIX"
assert any(x.use for x in pref.devices)
s.cycles.device = "GPU"
s.cycles.samples = 8
s.cycles.use_denoising = False
s.cycles.max_bounces = 1
s.render.use_persistent_data = True
s.render.fps = 60
s.render.resolution_x = 1920
s.render.resolution_y = 1080
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.image_settings.color_mode = "RGB"
s.render.image_settings.compression = 12
s.view_settings.view_transform = "Standard"
s.world = bpy.data.worlds.new("Stage")
s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.022, 0.037, 1)
bpy.ops.object.camera_add(location=(0, -8, 0), rotation=(np.pi / 2, 0, 0))
s.camera = bpy.context.object
s.camera.data.type = "ORTHO"
s.camera.data.ortho_scale = 4.48
ink = paint("Ink", (0.007, 0.013, 0.022))
line = paint("Line", (0.048, 0.084, 0.12))
light = paint("Paper", (0.88, 0.94, 1.0))
muted = paint("Muted", (0.36, 0.51, 0.64))
accent = paint("Motion", (0.97, 0.59, 0.19))
if "--lineup" in sys.argv:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from lineup import lineup

    lineup(s, ink, line, light, muted, accent)
else:
    rect("Foot", -2.24, -1.26, 4.48, 0.14, ink)
    rect("Header", -2.24, 1.12, 4.48, 0.14, ink)
    rect("Divider", -0.002, -1.12, 0.004, 2.24, line, 2.0)
    for i in range(5):
        rect("Height", -2.24, -1.07 + i * 0.5, 4.48, 0.002, line, 2.0)
        if i:
            label(f"{50 * i} см", 0, -1.07 + i * 0.5 + 0.03, 0.037, muted, False, "CENTER")
    phase = label("", -2.15, -1.19, 0.057, light, True)
    number = label("", 0, -1.19, 0.048, muted, False, "CENTER")
    label("60 Гц      /      × 0,5", 2.15, -1.19, 0.047, light, False, "RIGHT")
    bar = rect("Playhead", -2.24, -1.26, 1, 0.008, accent)
    bar.location.x = -2.24
    for v in bar.data.vertices:
        v.co.x += 2.24
    figures = []
    for k, cx, height, color in [
        ("B", -1.12, 160, (0.05, 0.36, 0.39)),
        ("T", 1.12, 184, (0.14, 0.24, 0.55)),
    ]:
        root = Path(k)
        r = np.load(root / "rig.npz")
        assert str(r["body_id"]) == k
        poses = np.load(root / "targets.npz")
        p, index = poses["p"], poses["index"]
        rest = r["vertices_cm"] * 0.01
        pattern = rest.copy()
        pattern[:, 2] *= 0.457 / (r["bone_heads_cm"][list(r["labels"]).index("neck01"), 2] * 0.01)
        obj = mesh(k, rest, r["faces"], surface("Suit " + k, color, False, False), pattern)
        obj.location = (cx, 0, -1.07 - rest[:, 2].min())
        obj.rotation_euler.z = -0.31
        label(f"Anny {k}     /     {height} см", cx - 0.95, 1.19, 0.058, light, True)
        info = label("", cx + 0.92, 1.19, 0.044, muted, False, "RIGHT")
        if test:
            ids = np.arange(0, dtype=int)
            path = np.empty((len(index), 0, 3))
        else:
            run = np.load(root / "free/trajectory.npz")
            ids = run["ids"]
            path = run["x"][:, : len(ids)]
            assert len(path) == len(index) == 318
        mask = r["region_weights"][ids, 1:3].sum(1) > 0.35
        figures.append((obj, p, index, ids, path, mask, info))
    seen = np.zeros(318, bool)

    def update(scene):
        k = scene.frame_current
        for obj, p, index, ids, path, mask, info in figures:
            v = p[index[k]].copy()
            if not test:
                shift = np.linalg.norm(path[k, mask] - v[ids[mask]], axis=1).max() * 1000
                info.body = f"Смещение груди до {shift:.1f} мм".replace(".", ",")
            v[ids] = path[k]
            obj.data.vertices.foreach_set("co", v.ravel())
            obj.data.update()
            actual = np.empty_like(v)
            obj.data.vertices.foreach_get("co", actual.ravel())
            np.testing.assert_array_equal(actual, v)
        phase.body = next(
            title
            for end, title in [
                (40, "Стойка"),
                (94, "Подъём рук"),
                (102, "Удержание"),
                (156, "Опускание рук"),
                (164, "Стойка"),
                (203, "Быстрый присед"),
                (218, "Стойка"),
                (248, "Разворот"),
                (318, "Остановка"),
            ]
            if k < end
        )
        number.body = f"SF7    /    VELLUM      ·      Кадр  {k:03}"
        bar.scale.x = 4.48 * (k + 1) / 318
        seen[k] = True

    bpy.app.handlers.frame_change_pre.append(update)
    s.frame_start, s.frame_end = 0, 317
    if test:
        for k in [0, 98]:
            s.frame_set(k)
            s.render.filepath = str(Path.cwd() / f"layout-{k}.png")
            bpy.ops.render.render(write_still=True)
    else:
        s.render.filepath = str(Path.cwd() / "frames") + "/"
        bpy.ops.render.render(animation=True)
        assert seen.all()
        print("Verified B and T", seen.sum(), flush=True)
