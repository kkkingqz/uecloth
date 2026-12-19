"""Validate packaged Studio runs. GPU query timings are asynchronous."""

from collections import defaultdict
import csv, re, sys
from pathlib import Path
import numpy as np


def table(path, rows):
    with path.open("w") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def metrics(rows):
    frame, gpu, cpu, solve, initial = np.vstack(rows).T
    ok = gpu > 0
    result = dict(
        frames=len(frame), valid_gpu=int(sum(ok)), effective_fps=round(float(1000 / np.mean(frame)), 2)
    )
    for label, col in [
        ("frame", frame),
        ("gpu", gpu[ok]),
        ("cpu", cpu),
        ("chaos", solve),
        ("first", frame[initial == 1]),
    ]:
        for q in (50, 95):
            result[f"{label}_p{q}_ms"] = round(float(np.percentile(col, q)), 3)
    return result


def report(folder, dest, partial=False):
    text = (folder / "run.log").read_text(errors="replace")
    assert (
        "TRP_RENDER api=Vulkan" in text
        and "hardware=1 timestamps=1" in text
        and "TRP_MATRIX_SWITCH_OK 15" in text
    )
    assert "TRP_SURFACE_FAILED" not in text
    passes = re.findall(
        r"TRP_STUDIO_PASS (\S+) frames=(\d+) valid_gpu=(\d+) rss=(\d+) peak=(\d+) cache=(\d+)", text
    )
    pairs = re.findall(r"TRP_STUDIO_PAIR (\w+) (\w+) load_ms=([.\d]+) hybrid=([01])", text)
    history = re.findall(
        r"TRP_STUDIO_SEEK (\w+) (\w+) clip=(\w+) frame=(\d+) ticks=(\d+) cold_max_mm=([.\d]+)", text
    )
    records = []
    groups = defaultdict(list)
    peaks = defaultdict(list)
    for key, n, gpu, rss, peak, cache in passes:
        k, c, tail = key.split("_", 2)
        clip, mode = tail.rsplit("_", 1)
        vals = np.loadtxt(folder / (key + ".csv"), delimiter=",", skiprows=1)
        assert (
            vals.shape == (int(n), 5)
            and np.isfinite(vals).all()
            and (vals[:, 0] == np.arange(len(vals))).all()
        )
        assert (vals[:, 1] > 0).all() and 0 < int(gpu) == sum(vals[:, 2] > 0)
        data = np.column_stack((vals[:, 1:], vals[:, 0] == 0))
        size = tuple(round(int(x) / 2**20, 2) for x in (rss, peak, cache))
        records.append(
            dict(
                body=k,
                item=c,
                clip=clip,
                mode=mode,
                **metrics([data]),
                rss_mib=size[0],
                peak_mib=size[1],
                cache_mib=size[2],
            )
        )
        for group in [(k, c, mode), ("all", "all", mode)]:
            groups[group].append(data)
            peaks[group].append(size)
    if not partial:
        restored = re.findall(r"TRP_STUDIO_RESTORED (\w+) (\w+) clip=(\w+) frame=(\d+)", text)
        assert restored == [r[:4] for r in history]
        assert "TRP_STUDIO_COMPLETE pairs=15" in text and len(pairs) == len(history) == 15
        assert len(records) == len(set(x[0] for x in passes)) == 507
        assert sum(int(x[1]) for x in passes) == 87633
        for k, c, _, hybrid in pairs:
            for mode in ["reference"] + (["live", "replay"] if int(hybrid) else []):
                runs = groups[k, c, mode]
                assert len(runs) == 13 and sum(map(len, runs)) == 2247
    summary = []
    for group in sorted(groups):
        k, c, mode = group
        result = metrics(groups[group])
        summary.append(
            dict(
                body=k,
                item=c,
                mode=mode,
                **result,
                max_rss_mib=max(x[0] for x in peaks[group]),
                max_cache_mib=max(x[2] for x in peaks[group]),
            )
        )
        if k == "all":
            print(mode, result)
    if partial:
        return
    dest.mkdir(parents=True, exist_ok=True)
    table(dest / "profile.csv", summary)
    table(dest / "clips.csv", records)
    table(
        dest / "reload.csv",
        [
            dict(body=k, item=c, load_ms=ms, hybrid=h, clip=name, frame=f, ticks=t, cold_max_mm=diff)
            for (k, c, ms, h), (a, b, name, f, t, diff) in zip(pairs, history, strict=True)
            if (k, c) == (a, b)
        ],
    )
    assert [(r[0], r[1]) for r in pairs] == [(r[0], r[1]) for r in history]


if __name__ == "__main__":
    report(Path(sys.argv[1]), Path(sys.argv[2]), "--partial" in sys.argv)
