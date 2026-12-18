"""Embed just the triangles that may meet the displayed section in each clip."""

import base64
import json
from pathlib import Path

import numpy as np
from compare_lift import inputs, read, rig, root, weights
from oscillation import profile


def clip(key, runs):
    arms = key in ("shoulder_transfer", "ramp_transfer")
    if arms:
        p, _, m = inputs()
        first = 120
    else:
        p, _, m = profile()
        first = 110

    def rows():
        for value, folder in runs:
            points, q = read(folder, len(p))
            world = weights(points)[:, 1] @ (q - p[:, points])
            if arms:
                trace = np.linalg.norm(world - world[135], axis=1)
            else:
                trace = world[:, 2] - world[-6:, 2].mean()
            yield points, q, {"value": value, "line": trace[first:].round(4).tolist()}

    return pack(key, arms, first, p, m, rows())


def pack(key, arms, first, p, m, rows, horizontal=False):
    """Share one subset of indexed triangles between all samples of one pose track."""
    n = len(p)
    pivot = list(rig["labels"]).index("spine02")
    trans = m[first:, pivot]

    def local(q):
        coords = np.einsum("tnj,tjk->tnk", q - trans[:, None, :, 3] * 10, trans[:, :, :3])

        return coords[:, :, [2, 0, 1]] if horizontal else coords

    f = rig["faces"]
    x, y, z = rig["vertices_cm"].T * 10
    mask = (x > 0) & (x < 180) & (z > 10) & (z < 455) & (y < 0)
    if horizontal:
        mask = (z > 135) & (z < 370) & (abs(x) < 205)
    f = f[mask[f].any(1)]
    ids, f = np.unique(f, return_inverse=True)
    f = f.reshape(-1, 3)
    shapes = [local(p[first:, ids])]
    samples = []
    for points, q, sample in rows:
        samples.append(sample)
        skin = p[first:].copy()
        skin[:, points] = q[first:]
        shapes.append(local(skin[:, ids]))
    # Keep one topology for linear interpolation before intersecting the plane.
    stack = np.array(shapes)
    lo = stack[:, :, :, 0].min((0, 1))
    hi = stack[:, :, :, 0].max((0, 1))
    level = 255 if horizontal else 80
    keep = (lo[f].min(1) < level + 0.1) & (hi[f].max(1) > level - 0.1)
    used, faces = np.unique(f[keep], return_inverse=True)
    packed = np.rint(stack[:, :, used] * 10).astype("<i2")
    print(first, n, len(used), packed.shape, packed.min((0, 1, 2)), packed.max((0, 1, 2)))
    return {
        "key": key,
        "arms": arms,
        "first": first,
        "count": n - first,
        "faces": faces.flatten().tolist(),
        "width": 3 * len(used),
        "coords": base64.b64encode(packed.tobytes()).decode(),
        "samples": samples,
    }


if __name__ == "__main__":
    html = Path(__file__).with_name("viewer.html").read_text()
    if Path("settings.json").exists():
        from preset import case

        settings = json.loads(Path("settings.json").read_text())
        name, value = next(iter(settings.items()))
        clips = [clip(name, [(value, case(settings))])]
    else:
        origin = (0, root / "series_follow")
        clips = [
            clip(
                "shoulder_transfer",
                [origin, (0.6, "shaped_0.6"), (1.17, "shaped_1.17"), (1.25, "shaped_1.25")],
            ),
            clip("ramp_transfer", [origin, (1.49, "ramp_1.49")]),
            clip("velocity_blend", [(0, "pulse_0"), (0.1, "pulse_0.1"), (0.98, "pulse_0.98")]),
            clip("pin_damping", [(0.01, "damping_0.01"), (0.2, "pulse_0")]),
        ]
    data = json.dumps(clips, separators=(",", ":"))
    Path("SF7_Chest_Control.html").write_text(html.replace("/*TRACKS*/", data))
