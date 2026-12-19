"""Collate the same reference/Chaos metrics across bodies and measure source retention."""

import csv, json, sys
from pathlib import Path
import numpy as np
from prepare import frames, figure
from measure import items
from report import summarize, table


def nested(data):
    return {
        k: sum(r[k] for r in data)
        for k in (
            "frames",
            "source_any",
            "any_hit",
            "new_any",
            "newly_affected",
            "new_skin",
            "new_self",
            "new_skin_pairs",
            "new_self_pairs",
        )
    }


def retention(src, code):
    g = np.load(src / (code + ".npz"))
    belt = np.unique(g["labels"][g["panel"] == "waistband"])
    rig = np.load(src / "rig.npz")
    hip = 10 * float(rig["hips_z"])
    waist = 10 * float(rig["waist_z"])
    current = None
    for name, block, first, _, x in frames(src, code):
        if current != block:
            current = block
            targets = np.load(src / f"block{block}/targets.npz")
            m = targets["m"][:, 0]
            with (src / f"block{block}" / code / "measured.csv").open() as csvfile:
                metrics = list(csv.DictReader(csvfile))
        sl = slice(first, first + len(x))
        peak = max(float(row["stretch99"]) for row in metrics[sl])
        row = dict(
            source_peak_stretch99=round(peak, 4),
            belt_first_mm="",
            belt_low_mm="",
            belt_last_mm="",
            belt_min_above_hips_mm="",
            belt_last_above_waist_mm="",
        )
        if len(belt):
            # Return the waistband to the reference root frame before measuring slip.
            pose = m[sl]
            np.testing.assert_allclose(np.linalg.det(pose[:, :, :3]), 1.0, atol=1.0e-5)
            delta = x[:, belt, :] * 1000 - pose[:, None, :, 3] * 10
            h = np.median((delta * pose[:, None, :, 2]).sum(2), axis=1)
            values = [h[0], h.min(), h[-1], h.min() - hip, h[-1] - waist]
            row.update(dict(zip(list(row)[1:], [round(float(v), 2) for v in values])))
        yield name, row


def collect(root, keys):
    full = []
    summary = []
    for key in keys:
        src = root / key
        assert figure(src) == key
        out = root / "UE" / key
        for code in items:
            variant = (
                "recording"
                if code == "W09" and not (root / "Room" / key / code / "support.bin").exists()
                else "contact"
                if key == "S" and code != "W49"
                else "line"
                if key == "S"
                else "matrix"
            )
            if (root / "Room" / key / code / "fit.txt").exists():
                variant = "lost"
            rows = []
            for data, (name, stats) in zip(
                summarize(src, out, code, variant), retention(src, code), strict=True
            ):
                assert name == data["clip"]
                if variant == "matrix":
                    data["variant"] = "contact"
                rows.append(dict(body=key, size="L", **data, **stats))
            assert len(rows) == 13 and sum(r["frames"] for r in rows) == 2247
            full.extend(rows)
            summary.append(
                dict(
                    body=key,
                    item=code,
                    variant=rows[0]["variant"],
                    source_clean=sum(r["source_any"] == 0 for r in rows),
                    clean=sum(r["any_hit"] == 0 for r in rows),
                    no_new=sum(r["new_any"] == 0 for r in rows),
                    **nested(rows),
                    free=rows[0]["free"],
                    blend=rows[0]["blend"],
                    source_peak_stretch99=max(r["source_peak_stretch99"] for r in rows),
                    min_belt_above_hips_mm=min(r["belt_min_above_hips_mm"] for r in rows),
                )
            )
            print(*summary[-1].values(), flush=True)
    table(root / "results.csv", full)
    table(root / "summary.csv", summary)
    table(
        root / "catalog.csv",
        [
            dict(
                body=k,
                garment=c,
                size="L",
                block=clip["block"],
                clip=clip["name"],
                first=clip["first"],
                frames=clip["count"],
                stream=f"{k}/{c}/sf7.bin",
                offset=clip["offset"],
            )
            for k in keys
            for c in items
            for clip in json.loads((root / "Room" / k / c / "frames.json").read_text())
        ],
    )


if __name__ == "__main__":
    collect(Path(sys.argv[1]), sys.argv[2:] or ["B", "S", "T"])
