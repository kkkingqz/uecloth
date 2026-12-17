"""Assemble, reopen and sample the three-layer Houdini scene."""

import csv
import sys
from pathlib import Path

import hou
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Exchange"))
from scene import guard


def checked(sop):
    geo = sop.geometry()
    if sop.errors() or sop.warnings() or geo is None:
        raise RuntimeError((sop.path(), sop.errors(), sop.warnings()))
    return geo


def pos(geo):
    return np.frombuffer(geo.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)[:, [0, 2, 1]] * [
        100,
        -100,
        100,
    ]


def build(total):
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.setFps(60)
    hou.playbar.setFrameRange(1, total)
    hou.playbar.setPlaybackRange(1, total)
    hou.setFrame(1)
    obj = hou.node("/obj").createNode("geo", "Anny_S", run_init_scripts=False)
    code = Path(__file__).with_name("source_sop.py").read_text()
    for name in ["SKELETON", "SKIN", "SPHERES"]:
        n = obj.createNode("python", name)
        n.parm("python").set(code)
    volume = n.createOutputNode("vdbfromparticles", "HARD_SDF")
    volume.setParms({"voxelsize": 0.002, "minvoxelradius": 1.0, "distancename": "surface"})
    preview = volume.createOutputNode("convertvdb", "HARD_SURFACE")
    preview.setParms({"conversion": 2, "adaptivity": 0.04})
    obj.node("SKIN").setDisplayFlag(True)
    obj.node("SKIN").setRenderFlag(True)
    obj.layoutChildren()
    name = str(Path.cwd() / "Anny_S.hiplc")
    hou.hipFile.save(name)
    hou.hipFile.load(name, suppress_save_prompt=True)
    return hou.node("/obj/Anny_S")


def main():
    guard("SF7.0")
    with open("timeline.csv") as f:
        timeline = list(csv.DictReader(f))
    obj = build(len(timeline))
    rig = np.load("rig.npz")
    skin = np.load("skin_cm.npy", mmap_mode="r")
    centres = rig["core_cm"]
    for i, row in enumerate(timeline):
        frame = int(row["frame"])
        if frame != (0 if row["clip"] == "stand" else 62 if row["clip"] == "walk" else 90):
            continue
        hou.setFrame(i + 1)
        pose = int(row["pose"])
        data = {}
        for key in ["SKELETON", "SKIN", "SPHERES", "HARD_SDF", "HARD_SURFACE"]:
            g = checked(obj.node(key))
            if i == 0:
                g.saveToFile(str(Path.cwd() / (key + ".bgeo.sc")))
            if key == "SKIN":
                np.testing.assert_allclose(pos(g), skin[pose], atol=1e-5)
                for field in ["mobility", "target_mm", "clearance_mm"]:
                    np.testing.assert_allclose(g.pointFloatAttribValues(field), rig[field], atol=0.0001)
                assert g.intrinsicValue("primitivecount") == len(rig["faces"])
            elif key == "SPHERES":
                np.testing.assert_allclose(pos(g), centres[pose], atol=1.0e-5)
                np.testing.assert_allclose(
                    g.pointFloatAttribValues("pscale"), rig["core_radius_cm"] / 100, atol=1.0e-7
                )
            elif key == "SKELETON":
                assert len(g.points()) == len(rig["labels"])
                data["joints"] = pos(g)
            elif key == "HARD_SDF":
                assert g.prim(0).attribValue("name") == "surface"
            elif key == "HARD_SURFACE":
                data["v"] = pos(g)
                faces = [tuple(v.point().number() for v in p.vertices())[::-1] for p in g.prims()]
                assert faces and all(len(a) in (3, 4) for a in faces)
                for n in [3, 4]:
                    data["f" + str(n)] = np.array([a for a in faces if len(a) == n], dtype="i").reshape(
                        -1, n
                    )
        print(row, len(data["v"]), flush=True)
        np.savez(row["clip"] + "_core.npz", pose=pose, frame=frame, **data)
    guard("SF7.0 complete")


if __name__ == "__main__":
    main()
