"""Compare streams with the original SF7 arrays and record silhouette overlap on rendered frames."""

import csv
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from prepare import frames, topology


def verify(src, cache, code="W49"):
    idx = json.loads((cache / "frames.json").read_text())
    scene = (cache / "clips.txt").read_text().splitlines()
    assert len(idx) == len(scene) - 1 == 13
    total = 0
    with (cache / "sf7.bin").open("rb") as stream:

        def expect(array):
            got = np.fromfile(stream, array.dtype, array.size)
            np.testing.assert_array_equal(got.view("u4"), array.ravel().view("u4"))

        expect(np.array([0x31504653, 1, 60, len(idx)], "<i4"))
        for points, ids, tri, uv, attr in topology(src, code):
            expect(np.array([points, len(ids), len(tri)], "<i4"))
            for a in (ids, tri, uv, attr):
                expect(a)
            assert np.array_equal(np.unique(ids), np.arange(points))
            print("points, render vertices, triangles", points, len(ids), len(tri) // 3)
        for k, (record, (name, block, first, x, y)) in enumerate(
            zip(idx, frames(src, code), strict=True)
        ):
            assert record == dict(
                name=name, block=block, first=first, count=len(x), offset=stream.tell()
            )
            fields = scene[k + 1].split("|")
            assert fields[0] == name and [int(t) for t in fields[2:4]] == [len(x), first]
            for body, cloth in zip(x, y, strict=True):
                expect(body)
                expect(cloth)
                total += 1
        assert total == 2247 and not stream.read(1)
        print("paired frames", total)


def compare(blender, ue):
    def bounds(mask):
        y, x = np.where(mask)
        return np.array([x.min(), y.min(), x.max(), y.max()])

    rows = []
    for k in ("stand", "walk", "squat", "return"):
        ref = np.asarray(Image.open(blender / (k + ".png")).convert("RGBA"))
        shot = np.asarray(Image.open(ue / (k + ".png")).convert("RGB"))
        assert ref.shape[:2] == shot.shape[:2] == (1080, 1280)
        body = ref[:, :, 3] >= 128
        actual = shot.max(2) > 24
        common = body & actual
        union = body | actual
        diff = np.abs(shot.astype(float) - ref[:, :, :3])
        row = dict(
            shot=k,
            reference_pixels=int(body.sum()),
            ue_pixels=int(actual.sum()),
            silhouette_iou=round(float(common.sum() / union.sum()), 6),
            bounds_error_px=int(np.abs(bounds(body) - bounds(actual)).max()),
            rgb_mae=round(float(diff[common].mean()), 3),
        )
        print(row)
        rows.append(row)
    with (ue / "comparison.csv").open("w") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:3]))
    if len(sys.argv) > 3:
        compare(*map(Path, sys.argv[3:]))
