"""Prepare Anny rest meshes and a sampled left upper arm for TRP."""
from importlib.metadata import version
from pathlib import Path
import base64
import json
import sys
import os

import anny
import numpy as np
import torch
import cuff

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Experiments/Anny"
# weight, muscle. Keep all other parameters constant.
SHAPES = {"base": (.5, .5), "slim": (.2, .5), "muscle": (.5, .9), "full": (.85, .5)}
ROWS, COLS = int(os.getenv("TRP_ARM_ROWS", "49")), 96
if ROWS not in (49, 97):
    raise ValueError("TRP_ARM_ROWS must be 49 or 97")


def cross2(a, b):
    return a[..., 0]*b[..., 1] - a[..., 1]*b[..., 0]


def arm(vertices, faces, shoulder, elbow, *, envelope=False):
    """Intersect the original triangles with planes then rays. Units are cm."""
    center = (shoulder + elbow) / 2
    up = shoulder - elbow
    up /= np.linalg.norm(up)
    right = np.cross(up, [0., -1., 0.])
    right /= np.linalg.norm(right)
    basis = np.stack([right, up, np.cross(right, up)])
    local = (vertices - center) @ basis.T
    tri = local[faces]
    keep = (tri[:, :, 1].max(1) >= -6) & (tri[:, :, 1].min(1) <= 6)
    tri = tri[keep]
    edges = np.stack([faces[keep], np.roll(faces[keep], -1, axis=1)], axis=-1).reshape(-1, 2)
    a = tri.reshape(-1, 3)
    b = np.roll(tri, -1, axis=1).reshape(-1, 3)
    angles = np.arange(COLS) * (2*np.pi/COLS)
    rays = np.stack([np.sin(angles), np.cos(angles)], axis=1)[:, None, :]
    radii, perimeters = [], []
    for y in np.linspace(-6., 6., ROWS):
        mask = (a[:, 1] > y) != (b[:, 1] > y)
        p, q = a[mask], b[mask]
        frac = (y-p[:, 1]) / (q[:, 1]-p[:, 1])
        segments = (p + frac[:, None]*(q-p))[:, ::2].reshape(-1, 2, 2)
        start = segments[:, 0]
        edge = segments[:, 1] - start
        det = cross2(rays, edge)
        with np.errstate(divide="ignore", invalid="ignore"):
            distance = cross2(start, edge) / det
            t = cross2(start, rays) / det
        valid = (distance > 0) & (t >= -1e-9) & (t <= 1+1e-9)
        hits = np.where(valid, distance, np.inf)
        radius = hits.min(1)
        if not np.isfinite(radius).all():
            raise ValueError(f"Missing ray hit at {y} cm")
        # Trace the actual polygon via shared edges of the source mesh. This
        # rejects rays which jumped across a gap onto a different contour.
        links = {}
        pairs = np.sort(edges[mask], axis=1).reshape(-1, 2, 2)
        for i, pair in enumerate(pairs):
            for key in pair:
                links.setdefault(tuple(key), []).append(i)
        closed, pending = set(), [hits[0].argmin()]
        while pending:
            index = pending.pop()
            if index in closed:
                continue
            closed.add(index)
            for key in pairs[index]:
                neighbors = links[tuple(key)]
                if len(neighbors) != 2:
                    raise ValueError(f"Open contour at {y} cm")
                pending.extend(neighbors)
        if envelope:
            # A belt spans the navel and spinal groove. Trace only the torso loop.
            ids = sorted(closed)
            radius = np.where(valid[:,ids], distance[:,ids], -np.inf).max(axis=1)
            if not np.isfinite(radius).all():
                raise ValueError(f"Incomplete torso at {y} cm")
        elif not closed.issuperset(hits.argmin(1)) or not np.all(
                valid[:, list(closed)].sum(1) == 1):
            raise ValueError(f"Arm is not a single radial contour at {y} cm")
        perimeters.append(np.linalg.norm(edge[sorted(closed)], axis=1).sum())
        radii.append(radius)
    return np.array(radii), np.array(perimeters), center, basis


@torch.inference_mode()
def export(out):
    torch.set_num_threads(4)
    model = anny.Anny(rig="anny", topology="anny", skinning_method="lbs").float()
    measures = anny.Anthropometry(model)
    faces = model.faces.numpy()
    uv = model.texture_coordinates.numpy()
    uv_faces = model.face_texture_coordinate_indices.numpy()
    weights = model.vertex_bone_weights.numpy()
    if (uv_faces.shape != faces.shape or uv_faces.min() < 0 or uv_faces.max() >= len(uv)
            or not np.isfinite(uv).all() or not np.allclose(weights.sum(1), 1., atol=1e-5)):
        raise ValueError("Invalid UV indices or bone weights")
    np.savez_compressed(out/"topology.npz", faces=faces, uv=uv, uv_faces=uv_faces,
                        weights=weights, indices=model.vertex_bone_indices.numpy(),
                        labels=model.bone_labels, parents=model.bone_parents)
    info = dict(anny=version("anny"), torch=torch.__version__, triangles=len(faces),
                vertices=len(weights), bones=model.bone_count, uv_count=len(uv),
                rows=ROWS, cols=COLS, shapes={})
    for name, (weight, muscle) in SHAPES.items():
        params = dict(age=2/3, gender=0., weight=weight, muscle=muscle, height=.5, proportions=.5)
        data = model(phenotype_kwargs=params)
        rest = data["rest_vertices"]
        xyz = rest[0].numpy().astype(float)*100
        heads = data["rest_bone_heads"][0].numpy().astype(float)*100
        if not np.isfinite(xyz).all() or faces.min() < 0 or faces.max() >= len(xyz):
            raise ValueError("Invalid rest geometry")
        r, perimeters, origin, basis = arm(
            xyz, faces, heads[model.bone_labels.index("upperarm01.L")],
            heads[model.bone_labels.index("lowerarm01.L")])
        adjacent = np.roll(r, 1, axis=1)
        sampled = np.sqrt(r**2 + adjacent**2 - 2*r*adjacent*np.cos(2*np.pi/COLS)).sum(1)
        np.savez_compressed(out/f"{name}.npz", vertices_cm=xyz, bone_heads_cm=heads,
                            rest_bone_poses_m=data["rest_bone_poses"][0].numpy(),
                            arm_center_cm=origin, arm_basis=basis, arm_radius_cm=r,
                            arm_perimeter_cm=perimeters)
        stats = dict(parameters=params, height_cm=round(measures.height(rest).item()*100, 2),
                     waist_cm=round(measures.waist_circumference(rest).item()*100, 2),
                     upper_arm_cm=round(float(perimeters[ROWS//2]), 2),
                     preview_max_girth_error_mm=round(float(abs(sampled-perimeters).max())*10, 3))
        print(name, stats)
        info["shapes"][name] = stats
    cuff.make(out, info, json.loads((out/"cuff.json").read_text()))
    (out/"summary.json").write_text(json.dumps(info, indent=2)+"\n")
    return info


def viewer(out, info):
    for name, stats in info["shapes"].items():
        r = np.load(out/f"{name}.npz")["arm_radius_cm"]
        stats["radius"] = r.round(5).ravel().tolist()
        ring = np.load(out/f"cuff-{name}.npz")["local_cm"][:COLS, ::2]
        stats["ring"] = ring.round(6).tolist()
    html = (SOURCE/"arm.html").read_text().replace("@MODEL@", json.dumps(info))
    for key in ("BaseColor", "Normal_DX", "Roughness"):
        raw = (SOURCE/"Materials"/f"T_Skin_{key}.png").read_bytes()
        html = html.replace(f"@{key}@", base64.b64encode(raw).decode())
    (out/"arm.html").write_text(html)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    viewer(folder, export(folder))
