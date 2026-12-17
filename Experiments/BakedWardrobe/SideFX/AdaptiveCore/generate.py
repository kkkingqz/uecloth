"""Native Houdini procedural volume build. Units m, Y up."""

import sys
import time
from pathlib import Path

import hou
import numpy as np
from model import compression, primitives, profile, read, vex

base = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(base / "Exchange"), str(base / "BodyRig")]
from houdini import checked, pos
from scene import guard
from smooth import extract


def generate(body):
    root = Path.cwd() / body
    root.mkdir(exist_ok=True)
    hou.hipFile.clear(suppress_save_prompt=True)
    obj = hou.node("/obj").createNode("geo", "Core_" + body, run_init_scripts=False)
    d = read(body)
    cfg = profile()
    m = compression(d, cfg)
    parts = primitives(d, cfg)
    np.savez(root / "maps.npz", **m)
    g = hou.Geometry()
    g.createPoints((d["vertices_cm"][:, [0, 2, 1]] * [0.01, 0.01, -0.01]).tolist())
    g.createPolygons(d["faces"][:, ::-1].tolist())
    for key in ("compression", "exclude"):
        g.addAttrib(hou.attribType.Point, key, 0.0)
        g.setPointFloatAttribValuesFromString(key, m[key].astype("f").tobytes())
    g.saveToFile(str(root / "source.bgeo.sc"))

    def node(typ, name, *inputs, **params):
        n = obj.createNode(typ, name)
        for i, src in enumerate(inputs):
            n.setInput(i, src)
        n.setParms(params)
        return n

    voxel = cfg["voxel_mm"]
    skin = node("file", "Skin", file=str(root / "source.bgeo.sc"))
    body_grid = node(
        "vdbfrompolygons",
        "SkinSDF",
        skin,
        voxelsize=voxel * 0.001,
        interiorbandvoxels=int(145 / voxel),
        exteriorbandvoxels=4,
    )
    minimum = node(
        "volumewrangle", "SkeletonMinimum", body_grid, snippet=vex(parts) + "\n@surface=core;"
    )
    gap = cfg["skin_margin_mm"] * 0.001
    buffer = cfg["core_margin_mm"] * 0.001
    erode = node(
        "volumewrangle",
        "AdaptiveErosion",
        body_grid,
        minimum,
        skin,
        snippet=f"""
int prim=-1;
vector uv;
float d=xyzdist(2,@P,prim,uv);
float ratio=primuv(2,"compression",prim,uv);
float cut=primuv(2,"exclude",prim,uv);
float inner=volumesample(1,0,@P)-{buffer};
float limit=@surface+{gap};
float adaptive=lerp(limit,inner,clamp(ratio+cut,0.0,1.0));
@surface=max(limit,min(inner,adaptive));
""",
    )

    def output(n, name, count):
        display = node("convertvdb", name + "Mesh", n, conversion=2, adaptivity=0.08)
        tri = node("divide", name + "Tri", display, numsides=3)
        reduced = node("polyreduce", name, tri, target=2, finalcount=count, equalizelengths=0.2)
        result = checked(reduced)
        v = pos(result) * 10
        f = extract(result, root / (name + ".obj"))
        assert not len(f["f4"])
        t = f["f3"]
        if np.linalg.det(v[t]).sum() < 0:
            t = t[:, ::-1].copy()
        np.savez(root / (name + ".npz"), v=v, f=t)
        result.saveToFile(str(root / (name + ".bgeo.sc")))
        print(body, name, len(v), len(t), np.linalg.det(v[t]).sum() / 6.0e6, flush=True)
        return reduced

    for n in (body_grid, minimum, erode):
        checked(n)
        print(n.name(), time.monotonic(), flush=True)
    stage = node("vdbrenormalizesdf", "ResetDistance", erode, iterations=4)
    for operation, param in [("open", "opening_mm"), ("close", "closing_mm")]:
        stage = node(
            "vdbreshapesdf",
            operation.title(),
            stage,
            operation=operation,
            voxeloffset=cfg[param] / voxel,
        )
    smooth = node(
        "vdbsmoothsdf",
        "Smooth",
        stage,
        operation="meanvalue",
        radius=round(cfg["smoothing_mm"] / voxel),
        iterations=3,
    )
    final = node(
        "volumewrangle",
        "Bounds",
        body_grid,
        minimum,
        smooth,
        snippet=f"""
float floor=volumesample(1,0,@P)-{buffer};
float result=volumesample(2,0,@P);
@surface=max(@surface+{gap},min(floor,result));
""",
    )
    output(minimum, "Minimum", 4000)
    output(erode, "Unfiltered", cfg["triangles"])
    n = output(final, "Collider", cfg["triangles"])
    n.setDisplayFlag(True)
    n.setRenderFlag(True)
    obj.layoutChildren()
    skin.parm("file").set("$HIP/source.bgeo.sc")
    hou.hipFile.save(str(root / "Core.hiplc"))
    hou.hipFile.load(str(root / "Core.hiplc"), suppress_save_prompt=True)
    check = checked(hou.node("/obj/Core_" + body + "/Collider"))
    np.testing.assert_allclose(pos(check) * 10, np.load(root / "Collider.npz")["v"], atol=0.001)


if __name__ == "__main__":
    guard("adaptive core")
    for name in sys.argv[1:]:
        generate(name)
    guard("complete")
