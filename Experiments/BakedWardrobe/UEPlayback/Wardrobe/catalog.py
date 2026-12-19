"""Create an SF7 wardrobe of independently streamed, paired recordings."""

from pathlib import Path
import csv, json, sys
import numpy as np
from measure import heights, items
from prepare import prepare
from Hybrid.support import write_support

# Approximate Chaos bend and warp/weft/bias stiffness, not Vellum coefficients.
profiles = {"rib": (0.55, 160, 55, 45), "linen": (0.86, 800, 500, 135), "denim": (0.95, 800, 500, 160)}


def depth_map(g, entry):
    h = heights(g)
    d = np.full(len(h), -np.inf)
    for top, bottom in entry["release_mm"]:
        depth = h - top
        if bottom is not None:
            depth = np.minimum(depth, bottom - h)
        d = np.maximum(d, depth)
    return d


def write(path, values):
    path.write_text("|".join(map(str, values)) + "\n")


def catalog(src, p0, dst):
    fabrics = json.loads((src / "Patterns/Womenswear/fabrics.json").read_text())["fabrics"]
    dst.mkdir(exist_ok=True)
    rows = []
    entries = []
    for key, entry in items.items():
        room = dst / key
        if "--descriptors-only" not in sys.argv:
            prepare(src, room, key, entry["title"])
        assert (room / "clips.txt").read_text().splitlines()[0] == f"Anny S|{key}|{entry['title']}|L"
        write(room / "color.txt", entry["color"])
        entries.append(key + "|" + entry["title"])
        g = np.load(src / (key + ".npz"))
        fabric = entry["fabric"]
        assert str(g["fabric"]) == fabric
        if "release_mm" in entry:
            counts = write_support(src, p0, room, key, depth_map(g, entry), entry["blend_mm"])
            write(room / "fabric.txt", [fabrics[fabric]["weight_g_m2"] / 1000, *profiles[fabric]])
        else:
            assert not (room / "support.bin").exists()
            counts = (len(g["start"]), len(g["start"]), 0, 0, 0, 0)
        rows.append([key, fabric, *counts])
        print(*rows[-1], flush=True)
    (dst / "wardrobe.txt").write_text("\n".join(entries) + "\n")
    with (dst / "zones.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow("item fabric total pins blend free proxy_points proxy_faces".split())
        writer.writerows(rows)


if __name__ == "__main__":
    catalog(*map(Path, sys.argv[1:4]))
