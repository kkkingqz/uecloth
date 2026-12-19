"""Per-clip audit of what was displayed. Use original triangle IDs, never subtract frame totals."""

import csv, re, sys
from pathlib import Path
import numpy as np
from prepare import frames
from measure import items, heights


def table(file, rows):
    with file.open("w") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def recorded(root, key, ref):
    path = root / (key + ".bin")
    assert path.stat().st_size == ref.nbytes
    return np.memmap(path, "f", "r", shape=ref.shape)


def summarize(src, d, code, variant):
    root = d / "contact" if variant == "contact" else d
    trial = root / code
    control = variant in ("recording", "lost")
    log = (d / "check09.log" if code == "W09" and control else trial / "log").read_text()
    assert "TRP_SURFACE_VERIFIED 2247" in log
    original = d / code if control else d / "original" / code
    if not control and "--partial" not in sys.argv:
        source = (original / "log").read_text()
        assert "TRP_SURFACE_VERIFIED 2247" in source and "TRP_WARDROBE_SWITCH_OK 5" in source
    g = np.load(src / (code + ".npz"))
    h = heights(g)
    hem = h >= h.max() - 15
    if control:
        pin = np.ones(len(h), bool)
        free = ~pin
    else:
        with (root / "Room" / code / "support.bin").open("rb") as data:
            _, n, proxy, _ = np.fromfile(data, "i", 4)
            pin = np.fromfile(data, "u1", n).astype(bool)
            free = np.fromfile(data, "f", n) == 1
    rests = {tuple(pair): v * 100 for pair, v in zip(g["edges"], g["rest"])}
    for key, block, first, skin, ref in frames(src, code):
        x = recorded(trial, key, ref)
        if "--partial" not in sys.argv:
            assert np.array_equal(recorded(original, key, ref), ref)
        assert np.array_equal(x[:, pin], ref[:, pin]) and np.array_equal(x[0], ref[0])
        pairs = np.loadtxt(trial / (key + "_pairs.csv"), dtype=int, skiprows=1, delimiter=",")
        assert pairs.shape == (len(ref), 6)
        count = np.count_nonzero(pairs, axis=0)
        observed = np.any(pairs[:, [1, 4]] > 0, axis=1)
        inherited = np.any(pairs[:, [0, 3]] > 0, axis=1)
        novel = np.any(pairs[:, [2, 5]] > 0, axis=1)
        error = delta = height = ms = 0.0
        if not control:
            springs = np.loadtxt(trial / (key + "_rest.csv"), skiprows=1, delimiter=",")
            error = max(abs(v - rests[tuple(sorted((u, w)))]) * 10 for u, w, v in springs)
            assert error < 0.00011
            delta = np.percentile(np.linalg.norm(x[:, free] - ref[:, free], axis=-1) * 1000, 95)
            height = abs(np.median(x[:, hem, 2] - ref[:, hem, 2], axis=1)).max() * 1000
            match = re.search(
                r"TRP_SKIRT "
                + key
                + r" n=(\d+) proxy=(\d+) pin_cm=(\S+) body_cm=(\S+) previous_cm=(\S+) solve_ms=(\S+)",
                log,
            )
            assert (
                int(match[1]) == len(x)
                and int(match[2]) == proxy
                and float(match[3]) == float(match[4]) == 0
            )
            ms = float(match[6]) / (len(x) - 1)
        yield dict(
            item=code,
            variant=variant,
            clip=key,
            block=block,
            first=first,
            frames=len(x),
            source_skin=count[0],
            skin=count[1],
            new_skin=count[2],
            source_self=count[3],
            self=count[4],
            new_self=count[5],
            source_any=int(inherited.sum()),
            any_hit=int(observed.sum()),
            new_any=int(novel.sum()),
            newly_affected=int((observed & ~inherited).sum()),
            new_skin_pairs=int(pairs[:, 2].sum()),
            new_self_pairs=int(pairs[:, 5].sum()),
            pins=int(pin.sum()),
            blend=int((~pin & ~free).sum()),
            free=int(free.sum()),
            rest_max_mm=round(error, 7),
            whole_delta95_mm=round(float(np.percentile(np.linalg.norm(x - ref, axis=2) * 1000, 95)), 2),
            free_delta95_mm=round(float(delta), 2),
            hem_peak_mm=round(float(height), 2),
            solve_ms=round(ms, 2),
        )


def run(src, d):
    all_rows = []
    grouped = []
    for code in items:
        for variant in (
            ["recording"] if code == "W09" else ["line"] if code == "W49" else ["line", "contact"]
        ):
            if (
                "--partial" in sys.argv
                and not (
                    (d / "contact" if variant == "contact" else d) / code / "reversals_pairs.csv"
                ).exists()
            ):
                continue
            rows = list(summarize(src, d, code, variant))
            assert len(rows) == 13 and sum(r["frames"] for r in rows) == 2247
            all_rows.extend(rows)
            counts = {
                k: sum(r[k] for r in rows)
                for k in (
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
            summary = dict(
                item=code,
                variant=variant,
                clean_clips=sum(r["any_hit"] == 0 for r in rows),
                no_new_clips=sum(r["new_any"] == 0 for r in rows),
                **counts,
            )
            grouped.append(summary)
            print(*summary.values(), flush=True)
    if "--partial" not in sys.argv:
        assert len(all_rows) == 104
        table(d / "results.csv", all_rows)
        table(d / "summary.csv", grouped)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:3]))
