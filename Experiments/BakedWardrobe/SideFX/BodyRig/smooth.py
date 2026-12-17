"""Compare the raw union to a Houdini smoothed SDF. Preserve the raw branch."""

import sys
from pathlib import Path

import hou
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Exchange"))
from houdini import checked, pos
from scene import guard


def extract(g, path):
    # Bulk OBJ topology avoids a Python HOM call for each polygon corner.
    g.saveToFile(str(path))
    faces = {3: [], 4: []}
    n = 0
    with path.open() as stream:
        for line in stream:
            if line.startswith("v "):
                n += 1
            if line.startswith("f "):
                row = [int(token.split("/")[0]) for token in line.split()[1:]]
                faces[len(row)].append(row)
    assert n == g.intrinsicValue("pointcount") and sum(map(len, faces.values())) == g.intrinsicValue(
        "primitivecount"
    )
    result = {}
    for k, rows in faces.items():
        f = np.asarray(rows, dtype="i").reshape(-1, k)
        assert np.all((f > 0) & (f <= n))
        result["f" + str(k)] = f - 1
    path.unlink()
    return result


def main():
    guard("SF7.0 filtered")
    root = Path.cwd()
    dst = root / "smooth"
    dst.mkdir(exist_ok=True)
    hou.hipFile.load(str(root / "Anny_S.hiplc"), suppress_save_prompt=True)
    obj = hou.node("/obj/Anny_S")
    n = obj.node("HARD_SDF").createOutputNode("vdbsmoothsdf", "SMOOTH_SDF")
    n.setParms({"operation": "meanvalue", "radius": 2, "iterations": 3})
    display = n.createOutputNode("convertvdb", "SMOOTH_SURFACE")
    display.setParms({"conversion": 2, "adaptivity": 0.04})
    obj.layoutChildren()
    hou.setFrame(1)
    hou.hipFile.save(str(root / "Anny_S_smooth.hiplc"))
    hou.hipFile.load(str(root / "Anny_S_smooth.hiplc"), suppress_save_prompt=True)
    obj = hou.node("/obj/Anny_S")
    lookup = np.load("rig.npz")["lookup"]
    for file in sorted(root.glob("*_core.npz"), key=lambda p: p.name != "stand_core.npz"):
        ref = np.load(file)
        frame = int(np.flatnonzero(lookup == ref["pose"])[0]) + 1
        hou.setFrame(frame)
        volume = checked(obj.node("SMOOTH_SDF"))
        surface = checked(obj.node("SMOOTH_SURFACE"))
        if frame == 1:
            volume.saveToFile(str(dst / "SMOOTH_SDF.bgeo.sc"))
            surface.saveToFile(str(dst / "SMOOTH_SURFACE.bgeo.sc"))
        v = pos(surface)
        faces = extract(surface, dst / "temp.obj")
        np.savez(dst / file.name, v=v, **faces, **{k: ref[k] for k in ("frame", "pose", "joints")})
        print(file.name, frame, len(v), flush=True)
    guard("SF7.0 done")


if __name__ == "__main__":
    main()
