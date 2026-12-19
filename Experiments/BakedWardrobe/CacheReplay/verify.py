"""Inspect the exact mesh sections returned by UE. Optional 30 Hz diagnostic is offline."""

from pathlib import Path
import ctypes as ct
import json
import sys
import numpy as np

from cache import inputs, Model, Metric
from common import norm, table


def contacts(p, x, f, g, lib):
    ptr = lambda a: ct.c_void_p(a.ctypes.data)
    p, x = [np.ascontiguousarray(v, dtype="d") * 10 for v in (p, x)]
    f, g = [np.ascontiguousarray(t, dtype="i") for t in (f, g)]
    assert f.min() >= 0 and f.max() < p.shape[1] and g.min() >= 0 and g.max() < x.shape[1]
    out = np.empty((len(x), 4), "i")
    lib.measure(len(x), p.shape[1], len(f), ptr(f), ptr(p), x.shape[1], len(g), ptr(g), ptr(x), ptr(out))
    return out[:, :2]


def sample(base, root):
    p = inputs(base)
    lib = ct.CDLL(str((root / "pairs.so").resolve()))
    lib.measure.restype = None
    index = json.loads((root / "index.json").read_text())
    log = (root / "editor.log").read_text(errors="replace")
    assert "TRP_TEE_COMPLETE" in log and log.count("TRP_TEE_CACHE clip=") == len(index)
    frames = []
    summary = []
    pos = 0
    models = {k: Model(p["p0"], p["p1"], k) for k in "BST"}
    original = (root / "poses.bin").open("rb")
    np.testing.assert_array_equal(np.fromfile(original, "<i4", 4), [0x43435254, 1, 60, len(index)])
    for clip, item in enumerate(index):
        k, name = item["body"], item["case"]
        m = models[k]
        g = Metric(base / item["pattern"])
        n, nb, nf, ng, nt = map(int, np.fromfile(original, "<i4", 5))
        assert f"TRP_TEE_CACHE clip={clip} frames={n} body={nb} tee={ng}" in log
        assert n == 181 and nb == item["nb"] and ng == len(g.form) == item["ng"]
        f = np.fromfile(original, "<i4", nf * 3).reshape(nf, 3)
        tri = np.fromfile(original, "<i4", nt * 3).reshape(nt, 3)
        np.testing.assert_array_equal(tri, g.tri)
        if nb == len(m.rest):
            np.testing.assert_array_equal(f, m.tri)
        assert original.tell() == item["offset"]
        shape = (n, nb + ng, 3)
        expect = np.memmap(root / "poses.bin", "<f4", "r", offset=original.tell(), shape=shape)
        got = np.memmap(root / "readback.bin", "<f4", "r", offset=pos, shape=shape)
        assert np.array_equal(expect.view("<u4"), got.view("<u4")), name
        pos += got.nbytes
        original.seek(got.nbytes, 1)
        skin = got[:, :nb]
        x = got[:, nb:].astype(float)
        hits = contacts(skin, x, f, tri, lib)
        # Evaluate the omitted odd samples, including the body, without resimulating.
        mid = (got[:-1:2] + got[2::2]) * 0.5
        interp = contacts(mid[:, :nb], mid[:, nb:], f, tri, lib)
        error = norm(mid[:, nb:] - x[1::2]) * 10
        hem = (x[:, m.hem, 2] - x[0, m.hem, 2]) * 10
        front = m.g.form[m.hem, 1] < np.median(m.g.form[m.hem, 1])
        ret = norm(x[-1] - x[0]) * 10
        ratio = [g.limits(v)[0] for v in x]
        for i in range(n):
            frames.append(
                dict(
                    body=k,
                    case=name,
                    frame=i,
                    pairs=hits[i, 0],
                    folds=hits[i, 1],
                    ratio=round(ratio[i], 7),
                    hem_mm=round(float(np.median(hem[i])), 4),
                    pairs30=interp[i // 2, 0] if i % 2 else hits[i, 0],
                    folds30=interp[i // 2, 1] if i % 2 else hits[i, 1],
                )
            )
        row = dict(
            body=k,
            case=name,
            vertices=ng,
            tee_kib=round(x.size * 4 / 1024, 1),
            contacts=int(np.count_nonzero(hits[:, 0])),
            self_frames=int(np.count_nonzero(hits[:, 1])),
            over=int(np.count_nonzero(np.asarray(ratio) > 1)),
            max_ratio=round(float(max(ratio)), 5),
            hem_mm=round(float(np.median(hem[90])), 2),
            front_mm=round(float(np.median(hem[90, front])), 2),
            back_mm=round(float(np.median(hem[90, ~front])), 2),
            return95_mm=round(float(np.percentile(ret, 95)), 2),
            new_contact30=int(np.sum((hits[1::2, 0] == 0) & (interp[:, 0] > 0))),
            new_self30=int(np.sum((hits[1::2, 1] == 0) & (interp[:, 1] > 0))),
            peak_error30_mm=round(float(error.max()), 3),
        )
        print(*row.values(), flush=True)
        summary.append(row)
    assert not original.read(1)
    original.close()
    assert pos == (root / "readback.bin").stat().st_size
    table(root / "frames.csv", frames)
    table(root / "comparison.csv", summary)
    print(len(frames), pos, "verified", flush=True)


if __name__ == "__main__":
    sample(*map(Path, sys.argv[1:]))
