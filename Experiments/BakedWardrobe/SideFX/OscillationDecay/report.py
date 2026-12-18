"""SF7. Compare the unchanged first recoil and the remaining motion separately."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from decay_config import here, params

sys.path.insert(0, str(here.parent))
from analysis import load, measure, read, rig, table
from drives import gains, region_map
from RegionalInertia.viewer import track


def check_pins(name, ids, n, ratio):
    raw = np.load(Path(name) / "actual.npz")
    mask = raw["mask"]
    values = raw["ratio"]
    count = np.count_nonzero(region_map(gains(name.split("_")[0], "body"))[ids])
    assert values.shape == mask.shape and len(values) == n
    assert count > 0 and (mask.sum(1) == count).all()
    # Compare after Vellum's first-step reorder. Other constraints must be unchanged.
    before = values[1]
    assert (mask[1:] == mask[1]).all()
    np.testing.assert_allclose(values[0, mask[0]], 0.01, atol=1e-7)
    np.testing.assert_allclose(np.sort(values[0]), np.sort(before), atol=1e-7)
    np.testing.assert_allclose(before[mask[1]], 0.01, atol=1e-7)
    expected = np.tile(before, (n - 1, 1))
    expected[n - 71 + 6 :, mask[1]] = ratio
    np.testing.assert_allclose(values[1:], expected, atol=1e-7)
    return count


def settle_ms(line, tolerance):
    # Require at least 10 consecutive samples inside the band through the end.
    outside = np.flatnonzero(abs(line) > tolerance)
    settled = int(outside[-1] + 1) if len(outside) else 0
    return settled * 1000 / 60 if settled <= len(line) - 10 else ""


def stats(line):
    line = np.asarray(line)
    assert line.shape == (71,) and np.isfinite(line).all()
    return {
        "first_span": np.ptp(line[:7]),
        "span": np.ptp(line),
        "settle_1mm_ms": settle_ms(line, 1),
        "settle_10pct_ms": settle_ms(line, 0.1 * max(abs(line[:7]))),
        "rms250_500": np.sqrt(np.mean(line[15:31] ** 2)),
        "span500": np.ptp(line[30:]),
        "last_span": np.ptp(line[-10:]),
    }


def inspect(name):
    action, key = name.split("_")
    mode, ratio = params(name)
    data = load(name, mode)
    _, _, _, ids, x, signals, _ = data
    pins = 0 if key == "body" else check_pins(name, ids, len(x), ratio)
    same_input = mode == "body"
    first_rms = first_max = ""
    if same_input:
        base_ids, base = read(action + "_body")
        np.testing.assert_array_equal(ids, base_ids)
        diff = x[:-64] - base[:-64]
        first_rms = np.sqrt(np.mean(diff**2))
        first_max = np.linalg.norm(diff, axis=2).max()
    result = measure(name, lambda _: data)
    with open(name + ".csv") as stream:
        rows = list(csv.DictReader(stream))
    result.update(
        tail_damping=ratio,
        controlled_pins=pins,
        prefix_rms=first_rms,
        prefix_max=first_max,
        pairs=sum(int(r["added_self"]) for r in rows),
        pairs_free=sum(int(r["added_self"]) for r in rows[-71:]),
        **stats(signals[-71:, 0]),
    )
    zones = [
        dict(case=name, zone=label, **stats(line))
        for label, line in zip(rig["zones"][1:], signals[-71:].T)
    ]
    return result, zones


def preview(names):
    clips = []
    for action in ("side", "turn", "fast"):
        group = [name for name in names if name.startswith(action + "_")]
        if not group:
            continue
        presets = {}
        for name in group:
            mode, ratio = params(name)
            title = {0.0: "0 · Слабее", 0.01: "0,01 · Исходное", 0.06: "0,06 · Сильнее"}.get(
                ratio, "Свои значения"
            )
            presets[name] = {
                "drive": mode,
                "title": title,
                "selected": name == group[-1],
                "tail_damping": ratio,
            }
        clip = track(action, group, presets)
        clips.append(dict(clip, decay=True))
    html = (here.parent / "ChestControl" / "viewer.html").read_text()
    Path("SF7_Decay.html").write_text(
        html.replace("/*TRACKS*/", json.dumps(clips, separators=(",", ":"), allow_nan=False))
    )


if __name__ == "__main__":
    names = sys.argv[1:]
    results = []
    areas = []
    for name in names:
        row, details = inspect(name)
        results.append(row)
        areas.extend(details)
    table("summary.csv", results)
    table("areas.csv", areas)
    preview(names)
