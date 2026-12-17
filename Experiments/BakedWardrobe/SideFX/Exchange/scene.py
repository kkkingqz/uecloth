"""SF2. Native Houdini nodes and Alembic ROP, no external input geometry."""

import sys
import time
from pathlib import Path

import hou
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from hython_probe import probe


def guard(stage):
    print(stage, flush=True)
    probe()
    if hou.hipFile.path().endswith(".hipnc") or list(Path.cwd().glob("*.hipnc")):
        raise RuntimeError("Unexpected non-commercial file")


def cook(sop, frame):
    hou.setFrame(frame)
    sop.cook(force=True)
    if sop.errors() or sop.warnings():
        raise RuntimeError((sop.errors(), sop.warnings()))
    geo = sop.geometry()
    return np.asarray([tuple(p.position()) for p in geo.points()]), geo


def reference(sop):
    coords = []
    for frame in range(1, 101):
        xyz, geo = cook(sop, frame)
        tri = np.array([[v.point().number() for v in p.vertices()] for p in geo.prims()], dtype="i")
        uv = np.array([[v.attribValue("uv")[:2] for v in p.vertices()] for p in geo.prims()])
        if not coords:
            faces, tex = tri, uv
        else:
            np.testing.assert_array_equal(faces, tri)
            np.testing.assert_array_equal(tex, uv)
        coords.append(xyz)
    xyz = np.array(coords)
    assert xyz.shape == (100, 221, 3) and faces.shape == (384, 3)
    assert np.isfinite(xyz).all() and np.isfinite(tex).all()
    assert (np.linalg.norm(np.diff(xyz, axis=0), axis=2).max(1) > 0.001).all()
    return {"points": xyz, "faces": faces, "uv": tex}


def output(rop, dst, first, last):
    guard("before " + dst.name)
    rop.parm("filename").set(str(dst))
    rop.parm("trange").set(1)
    rop.parmTuple("f").deleteAllKeyframes()
    rop.parmTuple("f").set((first, last, 1))
    start = time.monotonic()
    rop.render(frame_range=(first, last, 1), verbose=False)
    guard("after " + dst.name)
    print("export", dst.name, dst.stat().st_size, "bytes", time.monotonic() - start, "s", flush=True)
    if not dst.stat().st_size or rop.errors() or rop.warnings():
        raise RuntimeError((rop.errors(), rop.warnings()))


def create(folder):
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.setFps(60)
    hou.playbar.setFrameRange(1, 100)
    hou.playbar.setPlaybackRange(1, 100)
    obj = hou.node("/obj").createNode("geo", "surface", run_init_scripts=False)
    grid = obj.createNode("grid", "source")
    grid.setParms({"type": "poly", "surftype": "triangles", "orient": "zx", "rows": 13, "cols": 17})
    grid.parmTuple("size").set((0.73, 0.58))
    before, _ = cook(grid, 1)
    grid.parmTuple("size").set((0.92, 0.58))
    after, _ = cook(grid, 1)
    print("grid spans", np.ptp(before, 0), np.ptp(after, 0))
    np.testing.assert_allclose(np.ptp(before, 0), [0.73, 0, 0.58], atol=1e-6)
    np.testing.assert_allclose(np.ptp(after, 0), [0.92, 0, 0.58], atol=1e-6)
    sop = obj.createNode("python", "wave")
    sop.setInput(0, grid)
    sop.parm("python").set((here / "wave.py").read_text())
    sop.setDisplayFlag(True)
    sop.setRenderFlag(True)
    rop = hou.node("/out").createNode("alembic", "cache")
    rop.setParms({"use_sop_path": 1, "sop_path": sop.path(), "format": "ogawa", "save_attributes": 1})
    output(rop, folder / "static.abc", 1, 1)
    start = time.monotonic()
    data = reference(sop)
    print("cook and sample seconds", time.monotonic() - start)
    np.savez(folder / "reference.npz", **data)
    hou.setFrame(1)
    rop.parm("filename").set("$HIP/wave.abc")
    rop.parmTuple("f").set((1, 100, 1))
    guard("before save")
    file = folder / "wave.hiplc"
    hou.hipFile.save(str(file))
    guard("after save")
    assert file.is_file() and file.stat().st_size and Path(hou.hipFile.path()).samefile(file)


def reopen(folder, name):
    file = folder / "wave.hiplc"
    hou.hipFile.load(str(file), suppress_save_prompt=True)
    guard("after load")
    assert Path(hou.hipFile.path()).samefile(file) and hou.fps() == 60
    np.testing.assert_allclose(hou.node("/obj/surface/source").parmTuple("size").eval(), (0.92, 0.58))
    rop = hou.node("/out/cache")
    assert rop.parmTuple("f").eval() == (1.0, 100.0, 1.0)
    data = reference(hou.node("/obj/surface/wave"))
    with np.load(folder / "reference.npz") as original:
        for key, value in data.items():
            np.testing.assert_array_equal(value, original[key])
    print("all 100 frames match scene before save", flush=True)
    output(rop, folder / (name + ".abc"), 1, 100)


if __name__ == "__main__":
    guard("startup")
    folder = Path.cwd()
    if sys.argv[1] == "create":
        create(folder)
    else:
        reopen(folder, sys.argv[1])
