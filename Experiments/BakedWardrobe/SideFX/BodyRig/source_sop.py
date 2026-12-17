"""Embedded in the three Houdini Python SOPs. All positions in metres, Y up."""

from pathlib import Path

import hou
import numpy as np


def convert(p):
    return p[..., [0, 2, 1]] * np.array([0.01, 0.01, -0.01])


def attribute(name, values):
    a = np.ascontiguousarray(values, "f")
    geo.addAttrib(hou.attribType.Point, name, 0.0 if a.ndim == 1 else (0.0,) * a.shape[1])
    geo.setPointFloatAttribValuesFromString(name, a.tobytes())


node = hou.pwd()
geo = node.geometry()
root = Path(hou.expandString("$HIP"))
with np.load(root / "rig.npz") as rig:
    lookup = rig["lookup"]
    frame = round(hou.frame()) - 1
    pose = lookup[max(0, min(len(lookup) - 1, frame))]
    if node.name() == "SKIN":
        pts = np.load(root / "skin_cm.npy", mmap_mode="r")[pose]
        geo.createPoints(convert(pts).tolist())
        geo.createPolygons(rig["faces"][:, ::-1].tolist())
        tex = rig["uv"][rig["uv_faces"][:, ::-1]]
        uv = np.zeros((*tex.shape[:2], 3), "f")
        uv[:, :, :2] = tex
        geo.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
        geo.setVertexFloatAttribValuesFromString("uv", uv.tobytes())
        for key in ["mobility", "target_mm", "clearance_mm"]:
            attribute(key, rig[key])
        for label, column in zip(rig["zones"], rig["region_weights"].T):
            attribute("w_" + label.replace(".", "_"), column)
        mobility = rig["mobility"]
        attribute(
            "Cd",
            np.column_stack(
                [
                    0.09 + 0.9 * mobility**2,
                    0.18 + 0.6 * np.sin(np.pi * mobility),
                    0.32 + 0.5 * mobility - 0.8 * mobility**2,
                ]
            ),
        )
    elif node.name() == "SPHERES":
        geo.createPoints(convert(rig["core_cm"][pose]).tolist())
        attribute("pscale", rig["core_radius_cm"] * 0.01)
    else:
        heads = rig["bone_heads_cm"]
        point = np.column_stack([heads, np.ones(len(heads))])
        xyz = np.einsum("bij,bj->bi", rig["transform_cm"][pose], point)
        joints = geo.createPoints(convert(xyz).tolist())
        geo.addAttrib(hou.attribType.Point, "name", "")
        geo.setPointStringAttribValues("name", rig["labels"].tolist())
        for j, i in enumerate(rig["parents"]):
            if i >= 0 and i != j:
                edge = geo.createPolygon(is_closed=False)
                edge.addVertex(joints[i])
                edge.addVertex(joints[j])
