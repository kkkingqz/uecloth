"""Neckline check: what a garment from a pure Anny run touches once the head is MetaHuman's.

Usage:
  neckline_check.py RUN_DIR RAW RIG_NPZ ASSEMBLY_DIR OUT_JSON [--frame N]

RUN_DIR       one case of a garment run (has whole.bin), e.g. Fixed/A of
              Experiments/NecklineContact, the control on pure Anny A
RAW           the trajectory in that case: belt.raw (full) or partial.raw
RIG_NPZ       Anny_A_rig.npz of the same figure (Automation/anny-metahuman.sh)
ASSEMBLY_DIR  output of blender_assemble.py for that figure (preview_body.obj,
              preview_head.obj in the Anny frame, centimetres)

Chaos saw Anny's own neck and head. On the assembled character the body above
the cut is gone and the MetaHuman head, which is not in the cloth solver, takes
its place. For the chosen frame (default: last) the script measures, for the
garment vertices around the collar:
- the distance to the MetaHuman head surface and to the part of Anny it replaces,
  signed (negative = inside the surface);
- how many sit within 1, 3 and 5 mm or inside each surface;
- how far the MetaHuman neck surface lies from Anny's (the shape change the
  garment never felt).
The collar zone is every garment vertex whose nearest skin point lies on the
part of Anny that the head replaces, within 3 cm.
It is geometry only; the head is placed where blender_assemble.py put it.
"""
import argparse
import json
from pathlib import Path

import numpy as np

import meshtools as mt


def read_run(run, raw):
    with (run / "whole.bin").open("rb") as f:
        n, m = np.fromfile(f, "<i4", 2)
        rest = np.fromfile(f, "<f4", 4 * n).reshape(n, 4)[:, :3].astype(float)
        tri = np.fromfile(f, "<i4", 3 * m).reshape(m, 3)
        size, _ = np.fromfile(f, "<i4", 2)
    frames = np.memmap(run / raw, "<f4", "r").reshape(-1, n + size, 3)
    return rest, tri, frames, n


def similarity(src, dst):
    """Least-squares scale, rotation, translation with dst ~ s R src + t."""
    cs, cd = src.mean(0), dst.mean(0)
    a, b = src - cs, dst - cd
    u, sig, vt = np.linalg.svd(b.T @ a)
    d = np.sign(np.linalg.det(u @ vt))
    r = u @ np.diag([1, 1, d]) @ vt
    s = (sig * [1, 1, d]).sum() / (a * a).sum()
    return s, r, cd - s * r @ cs


def nearest(points, cloud, chunk=2048):
    idx = np.empty(len(points), int)
    dist = np.empty(len(points))
    for k in range(0, len(points), chunk):
        d = ((points[k:k + chunk, None] - cloud[None]) ** 2).sum(-1)
        idx[k:k + chunk] = d.argmin(1)
        dist[k:k + chunk] = np.sqrt(d.min(1))
    return idx, dist


def align_study(rest, anny_cm, body_index):
    """Study frame -> Anny frame (cm). Index match when the study uses Anny's topology."""
    if len(rest) == len(anny_cm):
        return similarity(rest, anny_cm)
    if len(rest) == len(body_index):
        return similarity(rest, anny_cm[body_index])
    # Different skin: iterate nearest points from a bounding-box start.
    s = np.ptp(anny_cm, 0).max() / np.ptp(rest, 0).max()
    r, t = np.eye(3), anny_cm.mean(0) - s * rest.mean(0)
    for _ in range(30):
        moved = s * rest @ r.T + t
        idx, _ = nearest(moved[::7], anny_cm)
        s, r, t = similarity(rest[::7], anny_cm[idx])
    return s, r, t


def closest_on_triangles(p, a, b, c):
    """Closest points on triangles (a, b, c) to points p, all (N, 3). Ericson's method."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = p - b
    d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - c
    d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    denom = np.where(va + vb + vc == 0, 1e-30, va + vb + vc)
    v, w = vb / denom, vc / denom
    out = a + ab * v[:, None] + ac * w[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        cases = [
            ((d1 <= 0) & (d2 <= 0), a),
            ((d3 >= 0) & (d4 <= d3), b),
            ((d6 >= 0) & (d5 <= d6), c),
            ((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + ab * (d1 / (d1 - d3))[:, None]),
            ((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + ac * (d2 / (d2 - d6))[:, None]),
            ((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0),
             b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))[:, None]),
        ]
    for mask, value in reversed(cases):
        out = np.where(mask[:, None], value, out)
    return out


def signed_distance(points, v, f, chunk=16, reach=6.):
    """Distance to the surface, negative inside (by the normal of the closest triangle).

    Only triangles within reach (cm) of the points' bounding box are searched.
    """
    lo, hi = points.min(0) - reach, points.max(0) + reach
    f = f[((v[f] >= lo) & (v[f] <= hi)).all(2).any(1)]
    fn = mt.face_normals(v, f)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    out = np.empty(len(points))
    for k in range(0, len(points), chunk):
        p = points[k:k + chunk]
        q = closest_on_triangles(np.repeat(p, len(f), 0), np.tile(a, (len(p), 1)),
                                 np.tile(b, (len(p), 1)), np.tile(c, (len(p), 1))).reshape(len(p), len(f), 3)
        d = np.linalg.norm(q - p[:, None], axis=2)
        j = d.argmin(1)
        side = np.sign(((p - q[np.arange(len(p)), j]) * fn[j]).sum(1))
        out[k:k + chunk] = d[np.arange(len(p)), j] * np.where(side == 0, 1, side)
    return out


def counts(d):
    return dict(vertices=int(len(d)), inside=int((d < 0).sum()), within_1mm=int((np.abs(d) < .1).sum()),
                within_3mm=int((np.abs(d) < .3).sum()), within_5mm=int((np.abs(d) < .5).sum()),
                deepest_inside_mm=round(float(-d.min() * 10) if (d < 0).any() else 0., 2),
                median_mm=round(float(np.median(d) * 10), 2))


def check(rest, tri, skin_k, garment_k, rig, body_v_cm, body_f, head_v_cm, head_f, zone_cm=3.):
    anny_cm = rig["vertices_m"] * 100
    s, r, t = align_study(rest, anny_cm, rig["body_vertices"])
    to_anny = lambda x: s * x @ r.T + t  # noqa: E731
    rest_a, skin_a, garment_a = to_anny(rest), to_anny(skin_k), to_anny(garment_k)
    # Anny's part that the head replaces: rest vertices with no close vertex in the assembled body.
    _, gone = nearest(rest_a, body_v_cm)
    removed = gone > .1
    if len(rest) == len(anny_cm):
        skin_only = np.zeros(len(rest), bool)
        skin_only[rig["body_vertices"]] = True
        removed &= skin_only            # not the eyeballs and mouth interior
    # Head triangles near the replaced part (the neck and lower head).
    _, head_gap = nearest(head_v_cm, rest_a[removed])
    near_head = (head_gap < 4.)[head_f].all(1)
    # Collar zone: garment vertices whose nearest skin point (in this frame) is on
    # the part the head replaces, and that are within zone_cm of it.
    idx, dist = nearest(garment_a, skin_a)
    zone = removed[idx] & (dist < zone_cm)
    g = garment_a[zone]
    _, fit = nearest(rest_a[::5], anny_cm)
    report = dict(alignment=dict(scale_to_anny_cm=round(float(s), 6), median_fit_mm=round(float(np.median(fit)) * 10, 3),
                                 max_fit_mm=round(float(fit.max()) * 10, 3)),
                  replaced_anny_vertices=int(removed.sum()), collar_zone_vertices=int(zone.sum()))
    if not zone.any():
        report["note"] = "no garment vertex within the collar zone"
        return report
    # Whole surfaces, so that no edge of a cut-out part gives a wrong side:
    # the assembled character (body + head) against Anny's skin in this frame.
    body_f = np.asarray(body_f)
    both_v = np.concatenate([body_v_cm, head_v_cm])
    both_f = np.concatenate([body_f, head_f + len(body_v_cm)])
    report["assembled_body_and_head"] = counts(signed_distance(g, both_v, both_f))
    report["anny_in_run"] = counts(signed_distance(g, skin_a, tri))
    surface = signed_distance(rest_a[removed], head_v_cm, head_f[near_head])
    report["neck_surface_change_mm"] = dict(median=round(float(np.median(surface) * 10), 2),
                                            p95_abs=round(float(np.percentile(np.abs(surface), 95) * 10), 2),
                                            max_abs=round(float(np.abs(surface).max() * 10), 2))
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("raw")
    p.add_argument("rig", type=Path)
    p.add_argument("assembly", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--frame", type=int, default=-1)
    a = p.parse_args()
    rest, tri, frames, n = read_run(a.run, a.raw)
    frame = np.asarray(frames[a.frame], float)
    rig = dict(np.load(a.rig))
    body_v, body_f = mt.read_obj(a.assembly / "preview_body.obj")
    head_v, head_f = mt.read_obj(a.assembly / "preview_head.obj")
    report = check(rest, tri, frame[:n], frame[n:], rig, body_v, body_f, head_v, head_f)
    report.update(run=str(a.run), raw=a.raw, frame=int(a.frame if a.frame >= 0 else len(frames) + a.frame),
                  frames=int(len(frames)))
    a.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
