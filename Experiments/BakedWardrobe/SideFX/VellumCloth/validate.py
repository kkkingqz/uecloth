"""Import or reopen each independent SF3 Alembic and compare world-space samples."""

import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np

root = Path.cwd()
reopen = sys.argv[-1] == "reopen"
assert "hou" not in sys.modules
ref = dict(np.load("reference.npz"))
truth = ref["points"][:, :, [0, 2, 1]] * [1.0, -1.0, 1.0]
faces = ref["faces"][:, ::-1]
uv = ref["uv"][:, ::-1]
assert truth.shape == (100, 441, 3)
start = time.monotonic()
if not reopen:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 60
    scene.render.fps_base = 1
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    assert bpy.ops.wm.alembic_import(
        filepath=str(root / "cloth.abc"), scale=1.0, as_background_job=False, set_frame_range=True
    ) == {"FINISHED"}
else:
    scene = bpy.context.scene
loaded = time.monotonic()
assert (scene.frame_start, scene.frame_end, scene.render.fps / scene.render.fps_base) == (1, 100, 60)
(obj,) = scene.objects
(mod,) = obj.modifiers
assert (
    mod.type == "MESH_SEQUENCE_CACHE"
    and not mod.cache_file.override_frame
    and not mod.cache_file.frame_offset
)
assert Path(bpy.path.abspath(mod.cache_file.filepath)).samefile(root / "cloth.abc")
if reopen:
    assert mod.cache_file.filepath == "//cloth.abc"
errors = []
for frame, expected in enumerate(truth, 1):
    scene.frame_set(frame)
    obj_eval = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = obj_eval.to_mesh()
    try:
        assert (len(mesh.vertices), len(mesh.polygons), len(mesh.loops)) == (441, 800, 2400)
        xyz = np.array([(obj_eval.matrix_world @ v.co)[:] for v in mesh.vertices])
        if frame == 1:
            pair = np.linalg.norm(xyz[:, None] - expected[None, :], axis=2) < 0.001
            assert np.array_equal(pair, np.eye(len(xyz), dtype=bool))
        tri = np.array([p.vertices[:] for p in mesh.polygons])
        np.testing.assert_array_equal(tri, faces)
        tex = np.array([q.uv[:] for q in mesh.uv_layers["uv"].data]).reshape(-1, 3, 2)
        diff = np.linalg.norm(xyz - expected, axis=1).max() * 1000
        bounds = max(abs(op(xyz, 0) - op(expected, 0)).max() for op in (np.min, np.max)) * 1000
        center = np.linalg.norm(xyz.mean(0) - expected.mean(0)) * 1000
        duv = abs(tex - uv).max()
        assert (
            np.isfinite([diff, bounds, center, duv]).all()
            and max(diff, bounds, center) <= 1
            and duv < 1e-6
        )
        errors.append([diff, bounds, center, duv])
    finally:
        obj_eval.to_mesh_clear()
scene.frame_set(1)
name = "reopen" if reopen else "import"
info = {
    "blender": bpy.app.version_string,
    "frames": len(errors),
    "maxima": np.max(errors, axis=0).tolist(),
    "check_s": time.monotonic() - loaded,
    "import_s": None if reopen else loaded - start,
}
if not reopen:
    mod.cache_file.filepath = "//cloth.abc"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root / "cloth.blend"), relative_remap=False) == {
        "FINISHED"
    }
(root / (name + ".json")).write_text(json.dumps(info, indent=2) + "\n")
print(info)
