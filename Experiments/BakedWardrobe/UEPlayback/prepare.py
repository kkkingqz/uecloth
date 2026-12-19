"""SF7 rendered surface cache. Inputs are exactly those consumed by PatternShowcase/record.py."""

import json
from pathlib import Path
import sys

import numpy as np

# IDs and Russian titles from record.py. Angles are in radians about Blender Z.
motions = {
    "stand": ("Стойка", -0.46),
    "walk": ("Ходьба", -0.46),
    "wide_step": ("Широкий шаг", -1.18),
    "leg_out": ("Отведение ноги", -0.28),
    "elbow": ("Сгибание руки", -0.85),
    "arms_up": ("Подъём рук", -0.78),
    "bend": ("Наклон вперёд", 1.05),
    "bend_arms": ("Наклон с подъёмом рук", 2.24),
    "sit": ("Посадка", -1.29),
    "squat": ("Приседание", -2.27),
    "turn": ("Поворот корпуса", -0.43),
    "rapid_squats": ("Быстрые приседания", -0.85),
    "reversals": ("Резкие развороты", -0.45),
}


def figure(src):
    with np.load(src / "rig.npz") as rig:
        key = str(rig.get("body_id", "S"))
    if key not in ("B", "S", "T"):
        raise ValueError(key)
    return key


def topology(src, code="W49"):
    rig, item = np.load(src / "rig.npz"), np.load(src / (code + ".npz"))
    start = item["start"]
    uv_faces = item["tri"][:, ::-1]
    np.testing.assert_array_equal(item["labels"][uv_faces], item["f"])
    attr = np.column_stack(
        (np.ones(len(start)), 0.20 + 0.76 * (start[:, 2] - start[:, 2].min()) / np.ptp(start[:, 2]))
    )
    # Split render vertices at UV seams only. Normals are computed on the welded surface.
    for f, t, uv, pattern in [
        (rig["faces"], rig["uv_faces"], rig["uv"], rig["vertices_cm"][:, [0, 2]] * 0.01),
        (item["f"], uv_faces, item["uv"] * 0.001, attr),
    ]:
        ids, order = np.unique(np.c_[f.ravel(), t.ravel()], axis=0, return_inverse=True)
        assert ids[:, 0].min() == 0 and ids[:, 0].max() < len(pattern)
        assert ids[:, 1].min() >= 0 and ids[:, 1].max() < len(uv)
        np.testing.assert_array_equal(ids[order.ravel(), 0], f.ravel())
        yield (
            len(pattern),
            ids[:, 0].astype("<i4"),
            order.ravel().astype("<i4"),
            uv[ids[:, 1]].astype("<f4"),
            pattern[ids[:, 0]].astype("<f4"),
        )


def frames(src, code="W49"):
    for block in range(3):
        root = src / f"block{block}"
        clips = json.loads((root / "clips.json").read_text())
        b, g = (np.load(root / code / (k + ".npy"), mmap_mode="r") for k in ("body", "cloth"))
        for name, (first, length) in clips.items():
            assert 0 <= first < first + length <= len(b) == len(g)
            yield (name, block, first, b[first : first + length], g[first : first + length])


def prepare(src, dst, code="W49", title="Джинсовая юбка"):
    dst.mkdir(exist_ok=False)
    mesh = list(topology(src, code))
    index = []
    with (dst / "sf7.bin").open("xb") as out:

        def meta(*a):
            np.asarray(a, "<i4").tofile(out)

        meta(0x31504653, 1, 60, len(motions))
        for n, ids, tri, uv, pattern in mesh:
            meta(n, len(ids), len(tri))
            for a in (ids, tri, uv, pattern):
                assert np.isfinite(a).all()
                a.tofile(out)
        for name, block, first, body, cloth in frames(src, code):
            assert body.shape[1:] == (mesh[0][0], 3) and cloth.shape[1:] == (mesh[1][0], 3)
            index.append(dict(name=name, block=block, first=first, count=len(body), offset=out.tell()))
            for b, g in zip(body, cloth):
                for part in (b, g):
                    assert np.isfinite(part).all() and part.dtype == np.dtype("<f4")
                    part.tofile(out)
    assert [r["name"] for r in index] == list(motions)
    (dst / "frames.json").write_text(json.dumps(index, indent=2))
    with (dst / "clips.txt").open("w", encoding="utf-8") as out:
        print("Anny " + figure(src), code, title, "L", sep="|", file=out)
        for c in index:
            title, angle = motions[c["name"]]
            print(c["name"], title, c["count"], c["first"], angle, sep="|", file=out)
    print(len(index), sum(c["count"] for c in index), (dst / "sf7.bin").stat().st_size)


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:]))
