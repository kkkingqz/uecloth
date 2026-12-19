"""Geometry of the surfaces UE submitted. Bin outputs use original SF7 vertex order, metres."""

from pathlib import Path
import ctypes as ct
import numpy as np
import csv
import sys
from bands import rows
from prepare import frames


def contacts(lib, skin, body, x, tri):
    ptr = lambda a: ct.c_void_p(a.ctypes.data)
    a = np.ascontiguousarray(skin, dtype=np.float64) * 1000
    b = np.ascontiguousarray(x, dtype=np.float64) * 1000
    out = np.empty((len(a), 4), "i")
    lib.measure(
        len(a),
        a.shape[1],
        len(body),
        ptr(body),
        ptr(a),
        b.shape[1],
        len(tri),
        ptr(tri),
        ptr(b),
        ptr(out),
    )
    return out


def edge_faces(tri, pin):
    d = {}
    for i, t in enumerate(tri):
        for a, b in zip(t, (t[1], t[2], t[0])):
            if pin[a] != pin[b]:
                d.setdefault(tuple(sorted((a, b))), []).append(i)
    return np.asarray([v for v in d.values() if len(v) == 2])


def crease(x, tri, links):
    q = x[:, tri[np.unique(links)]]
    n = np.cross(q[:, :, 1] - q[:, :, 0], q[:, :, 2] - q[:, :, 0])
    n /= np.maximum(1e-14, np.linalg.norm(n, axis=-1, keepdims=True))
    a, b = np.searchsorted(np.unique(links), links).T
    return np.degrees(np.arccos(np.clip(np.sum(n[:, a] * n[:, b], axis=2), -1, 1)))


def audit(src, trial):
    lib = ct.CDLL(str(src / "pairs.so"))
    lib.measure.restype = None
    g = np.load(src / "W49.npz")
    h = rows(g)
    tri = np.ascontiguousarray(g["f"], "i")
    body = np.ascontiguousarray(np.load(src / "rig.npz")["faces"], "i")
    pin = h < 180
    free = h >= 220
    rim = h > 385
    links = edge_faces(tri, pin)
    a, b = g["edges"].T
    cut = pin[a] != pin[b]
    rests = {tuple(pair): v * 100 for pair, v in zip(g["edges"], g["rest"])}
    output = []
    for key, block, first, skin, ref in frames(src):
        file = trial / (key + ".bin")
        if not file.exists():
            continue
        x = np.memmap(file, "f", "r", shape=ref.shape)
        assert file.stat().st_size == ref.nbytes
        assert np.array_equal(x[:, pin], ref[:, pin]) and np.array_equal(x[0], ref[0])
        springs = np.loadtxt(trial / (key + "_rest.csv"), skiprows=1, delimiter=",")
        errors = [abs(v - rests[tuple(sorted((u, w)))]) * 10 for u, w, v in springs]
        hits = np.vstack(
            [contacts(lib, skin[i : i + 12], body, x[i : i + 12], tri) for i in range(0, len(x), 12)]
        )
        lengths = np.linalg.norm(x[:, a] - x[:, b], axis=2) / g["rest"]
        fold = crease(x, tri, links)
        refold = crease(ref, tri, links)
        diff = np.linalg.norm(x - ref, axis=2) * 1000
        motion = np.linalg.norm(x[:, free] - x[:1, free], axis=2) * 1000
        hem = np.median((x[:, rim, 2] - ref[:, rim, 2]) * 1000, axis=1)
        summary = dict(
            clip=key,
            frames=len(x),
            skin_frames=int(sum(hits[:, 0] > 0)),
            skin_pairs=int(sum(hits[:, 0])),
            self_frames=int(sum(hits[:, 1] > 0)),
            self_pairs=int(sum(hits[:, 1])),
            rest_n=len(errors),
            rest_max_mm=round(max(errors), 7),
            pinned_max_mm=float(diff[:, pin].max()),
            join_ratio99=round(float(np.percentile(lengths[:, cut], 99)), 3),
            join_angle95=round(float(np.percentile(fold, 95)), 2),
            source_angle95=round(float(np.percentile(refold, 95)), 2),
            free_travel95_mm=round(float(np.percentile(motion, 95)), 2),
            free_delta95_mm=round(float(np.percentile(diff[:, free], 95)), 2),
            hem_z_peak_mm=round(float(abs(hem).max()), 2),
        )
        output.append(summary)
        print(*summary.values(), flush=True)
        np.savetxt(
            trial / (key + "_frames.csv"),
            np.column_stack((np.arange(len(x)), hits, hem, fold.max(axis=1))),
            delimiter=",",
            header="frame,skin,self,first_contact_cloth_triangle,first_self_cloth_triangle,hem_delta_mm,max_angle_deg",
            comments="",
            fmt="%d,%d,%d,%d,%d,%.4f,%.4f",
        )
    with (trial / "results.csv").open("w") as stream:
        w = csv.DictWriter(stream, fieldnames=output[0], lineterminator="\n")
        w.writeheader()
        w.writerows(output)


if __name__ == "__main__":
    audit(*map(Path, sys.argv[1:]))
