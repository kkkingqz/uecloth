"""Verify embedded payloads against the source simulations, not screenshots."""

import base64
import csv
import gzip
import hashlib
import json
import mmap
import os
from pathlib import Path

import numpy as np


def verify(file):
    start = file.find(b"const source=") + len(b"const source=")
    meta = json.loads(file[start : file.find(b";", start)])
    catalog = meta["catalog"]
    assert set(catalog) == {b + "-" + g for b in "SBT" for g in ("free", "tee", "skirt")}
    offset = {}
    start = 0
    marker = b'<script type="application/octet-stream" id="bin-'
    while (i := file.find(marker, start)) >= 0:
        i += len(marker)
        digest = file[i : i + 64].decode()
        begin = i + 66
        start = file.find(b"</script>", begin)
        assert start > begin
        assert digest not in offset
        assert hashlib.sha256(base64.b64decode(file[begin:start], validate=True)).hexdigest() == digest
        offset[digest] = (begin, start)
    assert set(offset) == {k for entry in catalog.values() for k in entry["blocks"].values()}
    rows = []
    for key, entry in catalog.items():
        if key == "S-free":
            # The original material basis is independently pinned to its archived SHA256.
            base = json.loads(Path("pack/S-free.json").read_text())
            assert entry == base
            continue
        b, item = key.split("-")
        root = Path(os.environ["j"]) / b if item == "free" else Path(b)
        s = entry["stats"]
        n = entry["steps"]

        def read(name, entry=entry):
            a, z = offset[entry["blocks"][name]]
            return gzip.decompress(base64.b64decode(file[a:z], validate=True))

        def motion(name, length):
            raw = np.frombuffer(read(name), "u1").reshape(2, -1)
            values = raw.T.copy().view("<i2").reshape(length, -1, 3)
            return np.cumsum(values, axis=0, dtype="<i2")

        run = np.load(root / item / "trajectory.npz")
        ids = run["ids"]
        x = run["x"]
        assert n == len(x)
        source = np.load(root / ("lift_targets.npz" if item == "tee" else "targets.npz"))
        index = np.frombuffer(read("poses"), "<u2")
        np.testing.assert_array_equal(source["index"], index)
        active = np.frombuffer(read("live"), "<u4")
        pos = motion("pose", len(source["p"]))
        delta = motion("knees", n)
        assert np.isfinite(x).all()
        worst = 0.0
        for t, i in enumerate(index):
            v = pos[i, ids].astype(float)
            v[np.searchsorted(ids, active)] += delta[t]
            worst = max(worst, np.abs(v * 0.05 - x[t, : len(ids)].astype(float) * 1000).max())
        assert worst < 0.052, (key, worst)
        if item == "free":
            continue
        g = np.load(root / item / "garment.npz")
        np.testing.assert_array_equal(g["f"].ravel(), np.frombuffer(read("clothTri"), "<u2"))
        np.testing.assert_allclose(
            g["rest"].ravel() * 1000, np.frombuffer(read("clothRest"), "<f4"), atol=0.0001
        )
        cloth = x[:, int(g["n"]) :].astype(float) * 1000
        shown = motion("cloth", n).astype(float) * 0.05
        if "clothOrigin" in entry["blocks"]:
            shown += np.frombuffer(read("clothOrigin"), "<f4").reshape(n, 1, 3)
        gar_err = np.abs(shown - cloth).max()
        assert gar_err < 0.026
        assert s["pattern"] == catalog["S-" + item]["stats"]["pattern"]
        assert s["contact"][0] == s["cloth_self"][0] == 0
        row = {
            "body": b,
            "item": item,
            "frames": n,
            "pattern_sha256": s["pattern"],
            "skin_error_mm": round(float(worst), 5),
            "cloth_error_mm": round(float(gar_err), 5),
        }
        for name in ("contact", "cloth_self", "skin_core", "skin_self_added"):
            row[name + "_frames"] = int(np.count_nonzero(s[name]))
            row[name + "_pairs"] = sum(s[name])
        row["uv_frames"] = ""
        row["uv_peak_faces"] = ""
        if item == "tee":
            mask = np.frombuffer(read("overUV"), "u1").reshape(n, -1)
            np.testing.assert_array_equal(mask.sum(1), s["overUV"])
            row["uv_frames"] = int(np.count_nonzero(s["overUV"]))
            row["uv_peak_faces"] = max(s["overUV"])
        rows.append(row)
        print(
            key,
            row["contact_frames"],
            row["cloth_self_frames"],
            row["skin_error_mm"],
            row["cloth_error_mm"],
        )
    with Path("summary.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    with (
        open("SF7_Studio.html", "rb") as stream,
        mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data,
    ):
        verify(data)
