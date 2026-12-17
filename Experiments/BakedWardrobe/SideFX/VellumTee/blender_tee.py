"""Validate the recorded tee and test openings with the original P1 Blender code."""

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Slide"))
from model import Model, table
from start import pairs, tree, wrapped


def check(p0, p1, p3, dest, k):
    m = Model(p0, p1, k)
    motion = np.load(p0 / k / "arms_up.npz")["transform_cm"]
    skin = np.load(p3 / k / "input.npz")["body"]
    path = np.load(dest / "shirt_cm.npy") * 0.01
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.fps = 60
    s.render.fps_base = 1
    s.unit_settings.system = "METRIC"
    assert bpy.ops.wm.alembic_import(
        filepath=str(dest / "tee.abc"), scale=1.0, set_frame_range=True, as_background_job=False
    ) == {"FINISHED"}
    (obj,) = s.objects
    (mod,) = obj.modifiers
    assert mod.type == "MESH_SEQUENCE_CACHE" and not mod.cache_file.frame_offset
    assert (s.frame_start, s.frame_end) == (1, 211)
    obs = []
    uv = m.g.uv * 0.01
    for i, expected in enumerate(path):
        j = max(0, i - 30)
        s.frame_set(i + 1)
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = ev.to_mesh()
        try:
            p = np.empty((1615, 3), "f")
            mesh.vertices.foreach_get("co", p.ravel())
            v = p.astype(float) @ np.array(ev.matrix_world)[:3, :3].T + np.array(ev.matrix_world)[:3, 3]
            ix = np.empty_like(m.g.tri, dtype="i")
            mesh.loops.foreach_get("vertex_index", ix.ravel())
            np.testing.assert_array_equal(ix, m.g.tri)
            tex = np.empty_like(uv, dtype="f")
            mesh.uv_layers["uv"].data.foreach_get("uv", tex.ravel())
            err = np.linalg.norm(v - expected, axis=1).max() * 1000
            uv_err = abs(tex - uv).max()
            assert err < 0.001 and uv_err < 1e-6, (i, err, uv_err)
            cloth = tree(v * 100, ix)
            obs.append(
                {
                    "index": i,
                    "phase": j,
                    "error_mm": err,
                    "uv_max": uv_err,
                    "wrapped": int(wrapped(m.g, v * 100, m.joints(motion[j]))),
                    "hits": len(tree(skin[j] * 100, m.tri).overlap(cloth)),
                    "folds": len(pairs(cloth, ix)),
                }
            )
        finally:
            ev.to_mesh_clear()
    table(dest / "blender.csv", obs)
    print(
        k,
        len(obs),
        "unwrapped",
        sum(not r["wrapped"] for r in obs),
        "hits",
        sum(r["hits"] > 0 for r in obs),
        "folds",
        sum(r["folds"] > 0 for r in obs),
    )


if __name__ == "__main__":
    check(*map(Path, sys.argv[-5:-1]), sys.argv[-1])
