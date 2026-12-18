"""Technical dual view. No interpolated motion, no repair of simulated frames."""

import os
import sys
from pathlib import Path

import bpy
import numpy as np

args = sys.argv[sys.argv.index("--") + 1 :]
studio = "--studio" in args
if studio:
    args.remove("--studio")
coupled = "--coupled" in args
if coupled:
    args.remove("--coupled")
    assert not studio
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "CoupledWardrobe"))
    from display import View
test = args[0] == "test"
root = Path(os.environ["CONTACT"]) / "tape" if test else Path(args[0])
rig = np.load(Path(os.environ["DENSE"]) / "rig.npz")
track = np.load("lift_targets.npz" if coupled and root.name == "tee" else "targets.npz")
garment = np.load(root / "garment.npz")
run = np.load(root / "trajectory.npz")
ids = None if studio else run["ids"]
body = rig["vertices_cm"].astype("f") / 100
sheet = garment["rest"]
frames = run["x"]
view = View(root.name, track, garment, frames) if coupled else None
tee = coupled and view.tee
if studio:
    ref = np.memmap("skin_mm.f32", "<f4", "r", shape=(437, 68558, 3))
    np.testing.assert_array_equal(np.fromfile("triangles.u32", "<u4").reshape(-1, 3), rig["faces"])
    assert len(frames) == len(ref) and int(garment["n"]) == 0
    checks = np.full(len(ref), np.nan)
    peaks = np.genfromtxt("preview.csv", delimiter=",", names=True)["chest_mm"]
else:
    ref = track["p"]
index = track["index"]
mat = track["m"]
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine = "CYCLES"
pref = bpy.context.preferences.addons["cycles"].preferences
pref.compute_device_type = "OPTIX"
pref.refresh_devices()
for device in pref.devices:
    device.use = device.type == "OPTIX"
assert any(d.use for d in pref.devices)
s.cycles.device = "GPU"
s.cycles.samples = 8 if coupled else 16
s.cycles.use_denoising = False
s.cycles.use_adaptive_sampling = False
s.render.use_persistent_data = True
s.cycles.max_bounces = 1
s.cycles.transparent_max_bounces = 24
s.render.fps = 60
s.render.resolution_x = 1920
s.render.resolution_y = 1080
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.image_settings.color_mode = "RGB"
s.render.image_settings.compression = 12
s.view_settings.view_transform = "Standard"
s.world = bpy.data.worlds.new("Slate")
s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.020, 0.034, 1)
bpy.ops.object.camera_add(location=(0, -8, 0), rotation=(np.pi / 2, 0, 0))
s.camera = bpy.context.object
s.camera.data.type = "ORTHO"
s.camera.data.ortho_scale = 3.84


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical_view import label, mesh, paint, rect, surface

white = paint("White", (0.9, 0.95, 1))
grey = paint("Grey", (0.41, 0.55, 0.64))
accent = paint("Amber", (1, 0.39, 0.10))
dark = paint("Ink", (0.008, 0.014, 0.024))
sea = paint("Sea", (0.017, 0.031, 0.047))
stroke = paint("Line", (0.072, 0.118, 0.156))
rect("Detail backdrop", -0.264, -1.08, 2.2, 2.16, sea, 2.8)
rect("Separator", -0.265, -1.08, 0.002, 2.16, stroke)
rect("Header", -1.92, 0.94, 3.84, 0.14, dark)
rect("Foot", -1.92, -1.08, 3.84, 0.15, dark)
rect("Floor line", -1.86, -0.868, 1.54, 0.002, stroke, 2.4)
label("SF7", -1.85, 1.01, 0.070, accent, True)
label("Anny S     /     347", -1.64, 1.01, 0.053, white, True)
label(
    view.title
    if coupled
    else "Движение из SF7 Studio    /    Юбка Vellum"
    if studio
    else "Подвижные объёмы   +   свободная юбка",
    -0.194,
    1.01,
    0.054,
    white,
    True,
)
label(
    "ИСХОДНИК    /    60 Гц" if studio else "VELLUM    /    60 Гц",
    1.85,
    1.01,
    0.041,
    grey,
    False,
    "RIGHT",
)
phase = label("", -1.85, -1, 0.055, white, True)
number = label("", -0.334, -1, 0.044, grey, False, "RIGHT")
info = label("Пояс 800 мм     /     520 связей     /     Без креплений к телу", -0.194, -1, 0.046, grey)
label("× 2,15", 1.85, -1, 0.044, accent, True, "RIGHT")
progress = rect("Playhead", -1.92, -1.08, 1, 0.009, accent)
progress.data.vertices.foreach_set(
    "co", np.array([[0, 0, 0], [1, 0, 0], [1, 0, 0.009], [0, 0, 0.009]], "f").ravel()
)
progress.location = (-1.92, -3, -1.08)
objects = []
a = np.arange(len(sheet)) % 104
pattern = np.c_[
    np.cos(2 * np.pi * a / 104), np.sin(2 * np.pi * a / 104), np.arange(len(sheet)) // 104 / 25
]
if tee:
    pattern = view.pattern
for close, yaw, scale in [
    (False, -0.33 if studio or coupled else 0.23, 1.0),
    (True, 2.34 if tee else -0.90, 2.15),
]:
    item = mesh("Anny", body, rig["faces"], surface("Suit", (0.078, 0.285, 0.39), close, False), body)
    skirt = mesh(
        "Tee" if tee else "Skirt",
        sheet,
        garment["f"],
        surface("Fabric", (1.0, 0.296, 0.068), close, True),
        pattern,
    )
    for obj in (item, skirt):
        obj.rotation_euler.z = yaw
        obj.scale = (scale,) * 3
    objects.append((item, skirt))


def update(scene):
    k = scene.frame_current
    data = frames[-1 if test else k]
    if studio:
        p = ref[k] / np.float32(1000.0)
    else:
        p = body.copy() if test else ref[index[k]].copy()
        p[ids] = data[: len(ids)]
    z = data[int(garment["n"]) :]
    for i, (person, fabric) in enumerate(objects):
        for obj, source in [(person, p), (fabric, z)]:
            obj.data.vertices.foreach_set("co", np.ascontiguousarray(source, "f").ravel())
            obj.data.update()
            if studio and obj is person:
                coordinates = np.empty_like(p)
                obj.data.vertices.foreach_get("co", coordinates.ravel())
                np.testing.assert_array_equal(coordinates, p)
                checks[k] = np.max(np.abs(coordinates.astype(float) * 1000 - ref[k]))
            if coupled:
                actual = np.empty_like(source, dtype="f")
                obj.data.vertices.foreach_get("co", actual.ravel())
                np.testing.assert_array_equal(actual, source)
            if i and tee:
                obj.location = (0.84, 0, -0.54)
            elif i and (studio or coupled):
                root = mat[k, 0]
                yaw = -0.90 - np.arctan2(root[1, 0], root[0, 0])
                obj.rotation_euler.z = yaw
                x, y, z0 = root[:, 3] / 100
                obj.location = (0.84 - 2.15 * (np.cos(yaw) * x - np.sin(yaw) * y), 0, -0.10 - 2.15 * z0)
            elif i:
                center = mat[k, 0, :, 3] / 100 if not test else np.zeros(3)
                obj.location = (0.84 - 2.15 * 0.7833 * center[1], 0, -0.10 - 2.15 * center[2])
            else:
                obj.location = (-1.09, 0, -0.046)
    if coupled:
        phase.body, info.body = view.text(k)
        number.body = f"Кадр  {k:03}"
        progress.scale.x = 3.84 * (k + 1) / view.count
        return
    if studio:
        phase.body = next(
            title
            for end, title in [
                (121, "Стойка"),
                (261, "Приседания"),
                (367, "Развороты"),
                (437, "Остановка"),
            ]
            if k < end
        )
        number.body = f"Кадр  {k:03}"
        progress.scale.x = 3.84 * (k + 1) / len(ref)
        info.body = f"В системе таза     /     Смещение груди до {peaks[k]:.1f} мм".replace(".", ",")
        return
    phase.body = next(
        title
        for stop, title in [
            (121, "Стойка"),
            (241, "Ходьба на месте"),
            (325, "Приседание"),
            (457, "Подъём рук"),
            (487, "Разворот"),
            (557, "Остановка"),
        ]
        if k < stop
    )
    number.body = f"Кадр  {k:03}"
    progress.scale.x = 3.84 * (k + 1) / 557


bpy.app.handlers.frame_change_pre.append(update)
s.frame_start, s.frame_end = 0, len(frames) - 1 if not test else 556
s.render.filepath = str((root if coupled else Path.cwd()) / "frames") + "/"
if test or len(args) > 1:
    for k in [120] if test else map(int, args[1:]):
        s.frame_set(k)
        s.render.filepath = str(Path.cwd() / f"{args[0]}-{k}.png")
        bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
    if coupled:
        assert view.seen.all()
        print("Verified Vellum frames", view.count, flush=True)
    if studio:
        assert np.isfinite(checks).all() and checks.max() < 0.0001
        np.savetxt("vertices.csv", checks, header="max_coordinate_error_mm", comments="")
