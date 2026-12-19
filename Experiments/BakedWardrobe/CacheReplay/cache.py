"""P1.6. Align the unchanged 181-frame arms-up clips, Z up in cm."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

bw = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(bw / "Slide"), str(bw / "Tee")]
from common import Metric
from model import Model

sources = dict(
    p0="2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz",
    p1="2026-12-17_09-48-50Z_P1_Tee_B_S_T_Blender_UE",
    p12="2026-12-17_10-44-02Z_P1_2_Tee_A01_Stretch_And_Motion",
    p13="2026-12-17_11-03-23Z_P1_3_ZOZO_PPF_Tee_A01_B_S_T",
    p14="2026-12-17_11-34-44Z_P1_4_Newton_VBD_Tee_A01_B_S_T",
    p15="2026-12-17_11-45-34Z_P1_5_Newton_Style3D_Tee_A01_B_S_T",
    sf4="2026-12-17_12-47-32Z_SF4_Vellum_Tee_A01_Anny_S_B",
    sf5="2026-12-17_13-38-42Z_SF5_Anny_S_Vellum_Tee_Resolution",
    sf7="2026-12-18_23-40-40Z_SF7_Studio_One_Size_Tee_and_Skirt_S_B_T",
    bt="2026-12-18_21-20-25Z_SF7_Anny_B_T_Regional_Tissue",
    dense="2026-12-18_13-59-37Z_SF7_Anny_S_137100_Outer_Surface",
)


def inputs(base):
    return {k: base / v for k, v in sources.items()}


def from_editor(folder, k):
    root = folder / "filtered" / k
    raw = subprocess.check_output(["zstd", "-qdc", root / "readback.bin.zst"])
    assert hashlib.sha256(raw).hexdigest() == (root / "readback.sha256").read_text().split()[0]
    # Filtered consists of stand, bend, arms_up, bend_arms.
    x = np.frombuffer(raw, "<f4").reshape(61 + 3 * 181, 13718 + 4 * 1615, 3)[242:423]
    return x[:, :13718].copy(), x[:, -1615:].copy()


def coupled(paths, k, clip, m):
    root = paths["sf7"] / k
    targets = np.load(root / "lift_targets.npz")
    np.testing.assert_array_equal(targets["m"][60:241], clip)
    geo = np.load(root / "tee/garment.npz")
    np.testing.assert_array_equal(geo["f"], m.g.tri)
    assert not geo["grip"].any()
    raw = np.load(root / "tee/trajectory.npz")
    ids = raw["ids"]
    x = raw["x"][60:241]
    skin = targets["p"][targets["index"][60:241]]
    skin[:, ids] = x[:, : len(ids)]
    rig = np.load((paths["dense"] if k == "S" else paths["bt"] / k) / "rig.npz")
    return skin * 100, rig["faces"], x[:, int(geo["n"]) :] * 100


def variants(p, k, m):
    clip = np.load(p["p0"] / k / "arms_up.npz")["transform_cm"]
    base = np.load(p["p13"] / k / "input.npz")
    np.testing.assert_array_equal(base["tri"], m.g.tri)
    np.testing.assert_array_equal(base["faces"], m.tri)
    skin = base["body"] * 100
    ue, shirt = from_editor(p["p12"], k)
    np.testing.assert_allclose(ue, skin, atol=0.0001)
    yield "P12_filtered", ue, m.tri, shirt, p["p0"]
    for source, case, name in [
        ("p13", "open", "PPF_open"),
        ("p14", "480-local", "VBD_local"),
        ("p15", "480-fineShell", "Style3D_dense"),
    ]:
        folder = p[source] / case / k
        a = np.load(folder / "blender_tee.npz")
        np.testing.assert_array_equal(a["frame"][30:], np.arange(181))
        if source != "p13":
            np.testing.assert_array_equal(np.load(p[source] / k / "input.npz")["body"], base["body"])
        pattern = folder if source == "p15" else p["p0"]
        g = Metric(pattern)
        np.testing.assert_array_equal(a["tri"], g.tri)
        np.testing.assert_allclose(a["uv_cm"], g.uv, atol=1e-6)
        cloth = a["positions_cm"][30:]
        yield name, skin, m.tri, cloth, pattern
        if source == "p15":
            np.testing.assert_array_equal(g.form[:1615], m.g.form)
            yield "Style3D_original", skin, m.tri, cloth[:, :1615], p["p0"]
    if k in "BS":
        yield (
            "Vellum_SF4",
            skin,
            m.tri,
            np.load(p["sf4"] / "baseline" / k / "shirt_cm.npy")[30:],
            p["p0"],
        )
    if k == "S":
        dense = np.load(p["sf5"] / "dense/shirt_cm.npy")[30:]
        yield "Vellum_dense", skin, m.tri, dense, p["sf5"] / "dense"
        yield "Vellum_original", skin, m.tri, dense[:, :1615], p["p0"]
        dest = p["sf5"] / "retained"
        ids = np.load(dest / "mapping.npz")["ids"]
        np.testing.assert_array_equal(ids[:1615], np.arange(1615))
        kept = np.load(dest / "shirt_cm.npy")[30:]
        np.testing.assert_allclose(kept, dense[:, ids], atol=1e-5)
        yield "Vellum_retained", skin, m.tri, kept, dest
    body, faces, tee = coupled(p, k, clip, m)
    yield "SF7_pressure", body, faces, tee, p["p0"]


def pack(base, root):
    p = inputs(base)
    index = []
    with (root / "poses.bin").open("wb") as stream:

        def meta(*args):
            np.asarray(args, "<i4").tofile(stream)

        meta(0x43435254, 1, 60, 0)
        for k in "BST":
            m = Model(p["p0"], p["p1"], k)
            for name, skin, f, x, pattern in variants(p, k, m):
                g = Metric(pattern)
                assert x.shape == (181, len(g.form), 3) and skin.shape == (181, int(f.max() + 1), 3)
                assert np.isfinite(x).all() and np.isfinite(skin).all()
                meta(len(x), skin.shape[1], len(f), x.shape[1], len(g.tri))
                np.asarray(f, "<i4").tofile(stream)
                np.asarray(g.tri, "<i4").tofile(stream)
                offset = stream.tell()
                for a, b in zip(skin, x):
                    np.asarray(a, "<f4").tofile(stream)
                    np.asarray(b, "<f4").tofile(stream)
                index.append(
                    dict(
                        body=k,
                        case=name,
                        nb=skin.shape[1],
                        ng=x.shape[1],
                        pattern=str(pattern.relative_to(base)),
                        offset=offset,
                    )
                )
                print(k, name, skin.shape, x.shape, flush=True)
        stream.seek(12)
        meta(len(index))
    assert len(index) == 23
    (root / "index.json").write_text(json.dumps(index, indent=2))


if __name__ == "__main__":
    pack(*map(Path, sys.argv[1:]))
