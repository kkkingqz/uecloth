"""Evaluate the Blender dependency graph at every sample. No Houdini modules."""

import csv
import os
import sys
from pathlib import Path

import bpy
import numpy as np

root = Path.cwd()
assert "hou" not in sys.modules and not os.getenv("HFS")
ref = dict(np.load(root / "reference.npz"))
# Houdini (Y up) to Blender (Z up). No fitted transform, scale or frame shift.
truth = ref["points"][:, :, [0, 2, 1]] * [1.0, -1.0, 1.0]
faces = ref["faces"]
uv = ref["uv"]
kind = sys.argv[-1]
static = kind == "static"
abc = root / (("wave" if kind == "reloaded" else kind) + ".abc")
if kind != "reloaded":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 60
    scene.render.fps_base = 1
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1
    assert bpy.ops.wm.alembic_import(
        filepath=str(abc), scale=1.0, as_background_job=False, set_frame_range=True
    ) == {"FINISHED"}
else:
    scene = bpy.context.scene
assert scene.render.fps / scene.render.fps_base == 60 and scene.unit_settings.scale_length == 1
(obj,) = [o for o in scene.objects if o.type == "MESH"]
if not static:
    assert (scene.frame_start, scene.frame_end) == (1, 100)
    (mod,) = obj.modifiers
    assert mod.type == "MESH_SEQUENCE_CACHE"
    assert Path(bpy.path.abspath(mod.cache_file.filepath)).samefile(abc)
    assert mod.cache_file.frame_offset == 0 and not mod.cache_file.override_frame
    if kind == "reloaded":
        assert mod.cache_file.filepath.startswith("//")

rows = []
positions = []
for frame in range(1, 2 if static else 101):
    scene.frame_set(frame)
    result = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = result.to_mesh()
    try:
        assert (len(mesh.vertices), len(mesh.polygons), len(mesh.loops)) == (221, 384, 1152)
        xyz = np.array([(result.matrix_world @ v.co)[:] for v in mesh.vertices])
        assert np.isfinite(xyz).all()
        tri = np.array([p.vertices[:] for p in mesh.polygons], dtype=int)
        tex = np.array([loop.uv[:] for loop in mesh.uv_layers["uv"].data]).reshape(-1, 3, 2)
        assert np.isfinite(tex).all()
        expected = truth[frame - 1]
        if frame == 1:
            # Establish a unique bijection geometrically before comparing by index.
            dist = np.linalg.norm(xyz[:, None] - expected[None, :], axis=2)
            mapping = dist.argmin(1)
            assert (dist < 0.001).sum(1).tolist() == [1] * len(xyz)
            np.testing.assert_array_equal(np.sort(mapping), np.arange(len(xyz)))
            print("same vertex order", np.array_equal(mapping, np.arange(len(xyz))))
            assert np.array_equal(mapping, np.arange(len(xyz)))
        np.testing.assert_array_equal(mapping[tri], faces[:, ::-1])
        uv_err = abs(tex - uv[:, ::-1]).max()
        assert uv_err < 1e-6
        a, b, c = xyz[tri].transpose(1, 0, 2)
        assert np.all(np.cross(b - a, c - a)[:, 2] > 0)
        diff = np.linalg.norm(xyz - expected[mapping], axis=1) * 1000
        box = np.stack([xyz.min(0), xyz.max(0)])
        box_err = abs(box - np.stack([expected.min(0), expected.max(0)])).max() * 1000
        center = np.linalg.norm(xyz.mean(0) - expected.mean(0)) * 1000
        assert max(box_err, center, diff.max()) <= 1.0
        move = np.linalg.norm(xyz - positions[-1], axis=1).max() * 1000 if positions else 0.0
        rows.append(
            {
                "test": kind,
                "frame": frame,
                "max_mm": diff.max(),
                "bbox_mm": box_err,
                "centroid_mm": center,
                "uv_max": uv_err,
                "step_mm": round(move, 6),
            }
        )
        positions.append(xyz)
    finally:
        result.to_mesh_clear()

if not static:
    assert min(r["step_mm"] for r in rows[1:]) > 1.0
    scene.frame_set(1)
if kind == "wave":
    mod.cache_file.filepath = "//wave.abc"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root / "wave.blend"), relative_remap=False) == {
        "FINISHED"
    }
with (root / (kind + ".csv")).open("w") as fp:
    w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
np.save(root / (kind + ".npy"), positions)
print(kind, "verified", len(rows), "frames", bpy.app.version_string)
