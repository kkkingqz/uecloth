"""Vellum Reference Frame SOP. Separate axes for rigid segments, no skin corrections."""

import hou
import numpy as np
from solve import acquire, code, geometry, node
from tracks import rig


def frames(mat, ids, inputs, animated, yup):
    labels = list(rig["labels"])
    regions = rig["zones"][1:]
    bones = []
    for zone in regions:
        k = zone.split(".")[0]
        if k in ("chest", "back"):
            bone = "spine02"
        elif k in ("flank", "abdomen", "glute"):
            bone = "root"
        else:
            bone = {
                "thigh": "upperleg01",
                "calf": "lowerleg01",
                "upperarm": "upperarm01",
                "forearm": "lowerarm01",
            }[k] + zone[-2:]
        bones.append(labels.index(bone))
    primary = rig["region_weights"][ids, 1:].argmax(1)
    groups = np.where(rig["mobility"][ids] > 0, np.array(bones)[primary], -1)
    hou.session.bone_groups = {
        int(k): np.flatnonzero(groups == k).tolist() for k in np.unique(groups) if k >= 0
    }
    src = code(
        "groups",
        """
pts=g.points()
for k,idx in hou.session.bone_groups.items():
    g.createPointGroup('part'+str(k)).add([pts[j] for j in idx])
""",
        [inputs[0]],
    )
    # A regular tetrahedron follows each bone, giving Vellum its full rigid motion.
    for k in hou.session.bone_groups:
        tag = str(k)
        pts = rig["bone_heads_cm"][k] + np.array([[5, 5, 5], [5, -5, -5], [-5, 5, -5], [-5, -5, 5]])
        p = yup(np.einsum("tij,nj->tni", mat[:, k], np.column_stack([pts, np.ones(4)])) / 100)
        f = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        setattr(hou.session, "ref" + tag, geometry(p[0], f, np.zeros(4, bool)))
        base = code("axis" + tag, "g.merge(hou.session.ref" + tag + ")")
        bone = animated("bone" + tag, p, (base, 0))
        src = node(
            "vellumrefframe",
            "frame" + tag,
            {
                "group": "part" + tag,
                "vmix": 0.85,
                "targetvmix": 0.0,
                "deltavthreshold": 0.0,
                "computeangular": 1,
                "substeps": 3,
            },
            [(src, 0), inputs[1], (bone, 0)],
        )
    attributes = [v.name() for v in acquire(src).pointAttribs()]
    print("reference frame", len(hou.session.bone_groups), attributes, flush=True)
    return [(src, 0), inputs[1]]
