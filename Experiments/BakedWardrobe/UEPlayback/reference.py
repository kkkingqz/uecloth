"""Blender OptiX reference. Same materials, geometry, angle and sample IDs as the original W49 movie."""

from pathlib import Path
import sys
import bpy
import numpy as np

src, target = map(Path, sys.argv[sys.argv.index("--") + 1 :])
target.mkdir(exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "SideFX"))
from technical_view import mesh, surface

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.refresh_devices()
for dev in prefs.devices:
    dev.use = dev.type == "OPTIX"
assert any(d.use for d in prefs.devices)
scene.cycles.device = "GPU"
scene.cycles.samples = 8
scene.cycles.max_bounces = 1
scene.cycles.use_denoising = False
scene.render.resolution_x, scene.render.resolution_y = 1280, 1080
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = True
scene.view_settings.view_transform = "Standard"
bpy.ops.object.camera_add(location=(0, -5, 0), rotation=(np.pi / 2, 0, 0))
scene.camera = bpy.context.object
scene.camera.data.type = "ORTHO"
scene.camera.data.ortho_scale = 2 * 1280 / 1080
rig, pattern = np.load(src / "rig.npz"), np.load(src / "W49.npz")
rest = rig["vertices_cm"] * 0.01
start = pattern["start"]
attr = start.copy()
attr[:, 2] = 0.20 + 0.76 * (start[:, 2] - start[:, 2].min()) / np.ptp(start[:, 2])
attr[:, 0] = 1
body = mesh("S", rest, rig["faces"], surface("Technical", (0.055, 0.187, 0.28), False, False), rest)
cloth = mesh("W49", start, pattern["f"], surface("Denim", (0.11, 0.41, 0.91), False, True), attr)
for shot, b, i, angle in [
    ("stand", 0, 121, -0.46),
    ("walk", 0, 242, -0.46),
    ("squat", 1, 754, -2.27),
    ("return", 1, 844, -2.27),
]:
    for obj, name in [(body, "body"), (cloth, "cloth")]:
        obj.rotation_euler.z = angle
        frame = np.load(src / f"block{b}/W49/{name}.npy", mmap_mode="r")[i]
        obj.data.vertices.foreach_set("co", frame.ravel())
        obj.data.update()
    scene.render.filepath = str(target / (shot + ".png"))
    bpy.ops.render.render(write_still=True)
