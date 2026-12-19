"""Find source contact regions and high stretch at the peak frames of each clip."""

from collections import Counter
import csv, ctypes as ct, sys
from pathlib import Path
import numpy as np
from prepare import frames
from measure import items
from report import table


def ptr(a):
    return ct.c_void_p(a.ctypes.data)


def histogram(values):
    return " ".join(f"{key}={n}" for key, n in Counter(values).most_common())


def peaks(root, key, code, lib):
    src = root / key
    rig = np.load(src / "rig.npz")
    f = np.ascontiguousarray(rig["faces"], "i")
    w, ids, labels = rig["weights"], rig["indices"], rig["labels"]
    g = np.load(src / (code + ".npz"))
    t = np.ascontiguousarray(g["f"], "i")
    panel = g["panel"][g["tri"][:, 0]]
    a, b = g["edges"].T
    panel_by_vertex = [set() for _ in g["start"]]
    for i, s in zip(g["labels"], g["panel"]):
        panel_by_vertex[i].add(s)
    names = np.array(
        ["+".join(sorted(panel_by_vertex[i] & panel_by_vertex[j])) or "seam" for i, j in zip(a, b)]
    )
    for name, block, start, skin, cloth in frames(src, code):
        with (src / f"block{block}" / code / "measured.csv").open() as stream:
            data = list(csv.DictReader(stream))[start : start + len(skin)]
        hits = [int(r["pairs"]) for r in data]
        worst = int(np.argmax(hits))
        zones = parts = ""
        if hits[worst]:
            p, x = [np.ascontiguousarray(z[worst] * 1000, dtype="d") for z in (skin, cloth)]
            pairs = np.empty((hits[worst], 2), "i")
            count = lib.locate(len(f), ptr(f), ptr(p), len(t), ptr(t), ptr(x), len(pairs), ptr(pairs))
            assert count == len(pairs)
            bones = {}
            for face in np.unique(pairs[:, 0]):
                tri = f[face]
                bone = np.bincount(ids[tri].ravel(), weights=w[tri].ravel()).argmax()
                bones[face] = labels[bone]
            zones = histogram(bones[i] for i in pairs[:, 0])
            parts = histogram(panel[pairs[:, 1]])
        j = int(np.argmax([float(r["stretch99"]) for r in data]))
        ratio = np.linalg.norm(cloth[j, a] - cloth[j, b], axis=1) / g["rest"]
        q = np.percentile(ratio, 99)
        assert abs(q - float(data[j]["stretch99"])) < 0.00002
        yield dict(
            body=key,
            item=code,
            clip=name,
            peak_skin_frame=worst if zones else "",
            peak_skin_pairs=hits[worst],
            bones=zones,
            panels=parts,
            peak_stretch_frame=j,
            stretch99=round(float(q), 5),
            top_edges=histogram(names[ratio >= q]),
        )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    lib = ct.CDLL(str(root / "locate.so"))
    table(
        root / "peaks.csv",
        [row for key in sys.argv[2:] or "BST" for code in items for row in peaks(root, key, code, lib)],
    )
