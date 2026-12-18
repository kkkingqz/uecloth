"""Compare all three actual profiles at the same point of the gravity test."""

import json
import os
from pathlib import Path

import bpy
import numpy as np
from technical_view import label, mesh, rect, surface


def lineup(scene, ink, line, light, muted, accent):
    scene.camera.data.ortho_scale = 5.7
    scene.render.resolution_x = 2736
    scene.render.resolution_y = 1152
    scene.cycles.samples = 16
    rect("Header", -2.85, 0.99, 5.7, 0.21, ink)
    rect("Footer", -2.85, -1.2, 5.7, 0.17, ink)
    for i in range(5):
        rect("Height", -2.85, -0.965 + i * 0.45, 5.7, 0.002, line, 2)
    for x in (-0.95, 0.95):
        rect("Divider", x, -1.03, 0.002, 2.02, line, 2)
    label("SF7    /    VELLUM", -2.77, -1.115, 0.054, accent, True)
    label(
        "Стойка под действием силы тяжести     ·     Кадр 39     ·     Единый масштаб",
        2.77,
        -1.115,
        0.05,
        muted,
        False,
        "RIGHT",
    )
    for key, cx, color in (
        ("S", -1.9, (0.47, 0.225, 0.09)),
        ("B", 0, (0.05, 0.36, 0.39)),
        ("T", 1.9, (0.14, 0.24, 0.55)),
    ):
        root = Path(os.environ["CONTACT"]) if key == "S" else Path(key)
        path = Path(os.environ["S_DENSE"]) if key == "S" else root
        pose = np.load(root / "targets.npz")
        run = np.load(root / ("inertia" if key == "S" else "free") / "trajectory.npz")
        rig = np.load(path / "rig.npz")
        v = pose["p"][pose["index"][39]].copy()
        ids = run["ids"]
        v[ids] = run["x"][39, : len(ids)]
        rest = rig["vertices_cm"] * 0.01
        pattern = rest.copy()
        pattern[:, 2] *= 0.457 / (rig["bone_heads_cm"][list(rig["labels"]).index("neck01"), 2] * 0.01)
        front = mesh(key, v, rig["faces"], surface("Suit " + key, color, False, False), pattern)
        front.location = (cx - 0.284, 0, -0.965 - rest[:, 2].min())
        side = front.copy()
        scene.collection.objects.link(side)
        side.location.x = cx + 0.755
        side.rotation_euler.z = -np.pi / 2
        profile = json.loads((Path(os.environ["P0"]) / key / "profile.json").read_text())
        label(f"Anny {key}", cx - 0.83, 1.096, 0.087, light, True)
        label(f"{profile['height_cm']} см", cx + 0.80, 1.096, 0.077, muted, False, "RIGHT")
    scene.render.filepath = str(Path.cwd() / "SF7_Anny_S_B_T.png")
    bpy.ops.render.render(write_still=True)
