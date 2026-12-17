"""Deliver a portable procedural generator and a separate fixed-topology animation scene."""

import os
import sys
from pathlib import Path

import hou
import numpy as np
from model import read

base = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(base.parent), str(base / "Exchange")]
from motions import CLIPS, skinner
from scene import guard


def scene(body):
    folder = Path.cwd() / body
    d = read(body)
    x = np.load(folder / "Reserve.npz")
    z = np.load(folder / "bound.npz")
    full = np.concatenate(
        [np.load(Path(os.environ["P0"]) / body / (clip + ".npz"))["transform_cm"] for clip in CLIPS]
    )
    t, pose = np.unique(full.reshape(len(full), -1), axis=0, return_inverse=True)
    params = {
        "pose": pose.reshape(-1),
        "transform": t.reshape(-1, *full.shape[1:]),
        "mobility": z["mobility"],
        "compression": z["compression"],
        "depth_mm": x["depth_mm"],
    }
    for key, v, f, i, w in [
        ("Skin", d["vertices_cm"] * 10, d["faces"], d["indices"], d["weights"]),
        ("Collider", x["v"], x["f"], x["indices"], x["weights"]),
        ("Minimum", z["minimum_mm"], z["minimum_faces"], z["minimum_indices"], z["minimum_weights"]),
    ]:
        for label, value in zip(["mm", "faces", "indices", "weights"], [v, f, i, w.astype("d")]):
            params[key + "_" + label] = value
    np.savez_compressed(folder / "Playback.npz", **params)
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.setFps(60)
    hou.playbar.setFrameRange(1, len(full))
    hou.playbar.setPlaybackRange(1, len(full))
    hou.setFrame(1)
    obj = hou.node("/obj").createNode("geo", body, run_init_scripts=False)
    code = Path(__file__).with_name("posed_sop.py").read_text()
    for key in ("Minimum", "Skin", "Collider"):
        obj.createNode("python", key).parm("python").set(code)
    obj.node("Collider").setDisplayFlag(True)
    obj.node("Collider").setRenderFlag(True)
    obj.layoutChildren()
    path = str(folder / "Animation.hiplc")
    hou.hipFile.save(path)
    hou.hipFile.load(path, suppress_save_prompt=True)
    for name in ("Skin", "Collider", "Minimum"):
        n = hou.node("/obj/" + body + "/" + name)
        skin = skinner(
            {"indices": params[name + "_indices"], "weights": params[name + "_weights"]},
            params[name + "_mm"] * 0.1,
        )
        for k in (0, 915, 1096, 1639):
            hou.setFrame(k + 1)
            g = n.geometry()
            assert g is not None and not n.errors(), n.errors()
            a = np.frombuffer(g.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)
            np.testing.assert_allclose(a[:, [0, 2, 1]] * [100, -100, 100], skin(full[k]), atol=0.0001)
            if not k:
                g.saveToFile(str(folder / (name + "_rest.bgeo.sc")))
    print(body, "playback verified", flush=True)


if __name__ == "__main__":
    guard("playback")
    for body in sys.argv[1:]:
        scene(body)
