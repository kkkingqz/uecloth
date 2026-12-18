"""Check each baked frame against the same subdivided skeletal pose."""

import ctypes as ct

import numpy as np
from scene import targets
from surface import apply

# isort: split
from evaluate import groups, keys, ptr


def audit():
    m = np.load("surface.npz")
    mapping = m["start"], m["ids"], m["weight"]
    groups_by_point = apply(mapping, np.eye(3)[groups]).argmax(axis=1)
    (_, _, p, _), _, index, _ = targets()
    poses = np.stack([apply(mapping, x) for x in p])
    data = np.load("baked.npz")
    skin, core = data["skin"], data["core"]
    f, cf = [np.ascontiguousarray(data[k], "i") for k in ("faces", "core_faces")]
    zones = groups_by_point[f].max(1).astype("i")
    lib = ct.CDLL("./areas.so")
    lib.count_by_area.restype = None
    results = np.zeros((len(index), 16), "i")
    for i in range(0, len(index), 40):
        batch = slice(i, i + 40)
        x, y, c = [np.ascontiguousarray(a, "d") for a in (poses[index[batch]], skin[batch], core[batch])]
        y *= 1000
        c *= 1000
        out = results[batch]
        lib.count_by_area(
            len(x),
            x.shape[1],
            len(f),
            ptr(f),
            ptr(x),
            c.shape[1],
            len(cf),
            ptr(cf),
            ptr(c),
            ptr(y),
            ptr(zones),
            ptr(out),
        )
        print(i, out.sum(0), flush=True)
    np.savetxt(
        "surface_contacts.csv", results, fmt="%d", delimiter=",", header=",".join(keys), comments=""
    )
    print(dict(zip(keys, results.sum(0).tolist())))


if __name__ == "__main__":
    audit()
