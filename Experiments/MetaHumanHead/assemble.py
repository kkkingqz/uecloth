"""Anny body + MetaHuman head: alignment, neck seam and skeleton in one call.

Pure NumPy, shared by blender_assemble.py (real files) and test_assembly.py
(stand-in head). Inputs are already read from files; see blender_assemble.py.
"""
import itertools

import numpy as np

import meshtools as mt
import neck_rig
import neck_seam


def weld(v, f, tol=1e-6):
    """Merge vertices with equal positions (Unreal splits them at UV seams)."""
    key = np.round(v / tol).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.ravel()
    return v[first], inverse[f], first


def head_skin(v, f):
    """The largest connected piece of the head mesh: the skin (not eyes, teeth, lashes)."""
    wv, wf, first = weld(v, f)
    labels = mt.components(len(wv), wf)
    main = np.bincount(labels).argmax()
    sv, sf, used = mt.compact(wv, wf, labels[wf[:, 0]] == main)
    return sv, sf, first[used]


def rotations24():
    out = []
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            r = np.zeros((3, 3))
            for row, (col, s) in enumerate(zip(perm, signs)):
                r[row, col] = s
            if np.isclose(np.linalg.det(r), 1):
                out.append(r)
    return out


def align(head_v, head_f, anny_neck, anny_head, floor_offset, forward=np.array([0., -1., 0.])):
    """Find how the imported head sits in the Anny frame.

    Tries the 24 axis rotations and unit scales 1, 0.01 and 100 after removing
    the export's floor offset. The neck border centre must land on Anny's neck,
    the head must be above it and the face must point forward (-Y in Anny).
    Returns (4x4 matrix, report).
    """
    loop, _ = neck_seam.neck_border(head_v, head_f)
    border_c = head_v[loop].mean(0)
    centre = head_v.mean(0)
    up = np.array([0., 0., 1.])
    best = None
    for r in rotations24():
        for s in (1., .01, 100.):
            m = np.eye(4)
            m[:3, :3] = s * r
            m[:3, 3] = -floor_offset
            bc, hc = m[:3, :3] @ border_c + m[:3, 3], m[:3, :3] @ centre + m[:3, 3]
            rise = (hc - bc) @ up
            face = (hc - bc) @ forward
            miss = np.linalg.norm(bc - (anny_neck + anny_head) / 2)
            score = miss + (rise <= 0) * 10 + (face <= 0) * 10
            if best is None or score < best[0]:
                best = (score, m, miss, rise, face)
    score, m, miss, rise, face = best
    report = dict(scale=float(np.linalg.norm(m[:3, 0])), rotation=np.round(m[:3, :3] / np.linalg.norm(m[:3, 0])).tolist(),
                  neck_centre_miss_mm=round(miss * 1000, 1), head_above_border_mm=round(rise * 1000, 1),
                  face_forward_mm=round(face * 1000, 1))
    if score > .05:
        raise ValueError(f"Could not place the head on Anny's neck: {report}. Pass --head-matrix.")
    return m, report


def transform(m, points):
    return points @ m[:3, :3].T + m[:3, 3]


def transform_joint(m, joint):
    """Move a 4x4 joint into the Anny frame, keeping it a rigid, unit-scale transform."""
    out = m @ joint
    for k in range(3):
        out[:3, k] /= np.linalg.norm(out[:3, k])
    return out


def build(rig, head_v, head_f, joints, border_weights_by_name, head_matrix=None, cut_below_m=.004, falloff_m=.03):
    """rig: the Anny_<P>_rig.npz arrays. head_v/head_f: head skin as imported.

    joints: {name: (4x4 world matrix, length)} non-facial head joints as imported.
    border_weights_by_name: list over head vertices of {joint name: weight}
    (only the neck border is used). Returns everything blender_assemble.py needs.
    """
    labels = list(rig["bone_labels"])
    heads = rig["bone_heads_m"]
    body_v = rig["vertices_m"][rig["body_vertices"]]
    body_f = rig["body_faces"]
    uv_full = rig["uv"][rig["uv_faces"]]
    # UV corners of the body triangles: body faces keep the order of the full faces.
    full_faces = rig["faces"]
    keep_face = np.isin(full_faces[:, 0], rig["body_vertices"])
    uv_body = uv_full[keep_face]
    if head_matrix is None:
        head_matrix, align_report = align(head_v, head_f, heads[labels.index("neck01")],
                                          heads[labels.index("head")], rig["floor_offset_m"])
    else:
        align_report = dict(given=np.asarray(head_matrix).tolist())
    hv = transform(head_matrix, head_v)
    mh = {n: (transform_joint(head_matrix, m), length * np.linalg.norm(head_matrix[:3, 0]))
          for n, (m, length) in joints.items()}
    seam = neck_seam.fit(body_v, body_f, hv, head_f, body_uv_corners=uv_body,
                         cut_below_m=cut_below_m, falloff_m=falloff_m)
    skeleton = neck_rig.rebuild(labels, rig["bone_parents"], rig["rest_bone_poses_m"], mh)
    # Body vertex -> full Anny vertex for the source indices.
    src_full = rig["body_vertices"][seam["src_idx"]]
    I, W = neck_rig.combine_sources(src_full, seam["src_w"], rig["indices"], rig["weights"])
    I, W = skeleton["remap"](I, W)
    names = skeleton["names"]
    # The shared border takes the head's own weights, so both sides stay together
    # in every pose; the band below blends into them.
    border = seam["border_vertices"]
    head_border = seam["head_border"]
    unknown = set()
    border_rows = []
    for hb in head_border:
        row = {}
        for n, w in border_weights_by_name[hb].items():
            if n not in names:
                unknown.add(n)
                n = "head"
            row[names.index(n)] = row.get(names.index(n), 0.) + w
        total = sum(row.values())
        border_rows.append({k: w / total for k, w in row.items()})
    frame = seam["frame"]
    _, tb, _ = neck_seam.cylindrical(hv[head_border], frame)
    _, tv, _ = neck_seam.cylindrical(seam["vertices"], frame)
    blend = np.zeros(len(seam["vertices"]))
    h, _, _ = neck_seam.cylindrical(seam["vertices"], frame)
    hb_h, _, _ = neck_seam.cylindrical(hv[head_border], frame)
    order = np.argsort(tb)
    ext_t = np.concatenate([tb[order][-1:] - 2 * np.pi, tb[order], tb[order][:1] + 2 * np.pi])
    ext_h = np.concatenate([hb_h[order][-1:], hb_h[order], hb_h[order][:1]])
    depth = np.interp(tv, ext_t, ext_h) - h
    x = np.clip(1 - depth / falloff_m, 0, 1)
    near_axis = neck_seam.cylindrical(seam["vertices"], frame)[2] < 2 * neck_seam.cylindrical(hv[head_border], frame)[2].max()
    blend[near_axis & (depth > -1e-9) & (depth < falloff_m)] = (x * x * (3 - 2 * x))[near_axis & (depth > -1e-9) & (depth < falloff_m)]
    blend[border] = 1.
    nearest = np.array([np.argmin(np.abs(np.angle(np.exp(1j * (tb - t))))) for t in tv])
    rows = []
    for r in range(len(seam["vertices"])):
        row = {int(i): float(w) for i, w in zip(I[r], W[r]) if w > 0}
        if blend[r] > 0:
            mixed = {k: w * (1 - blend[r]) for k, w in row.items()}
            for k, w in border_rows[nearest[r]].items():
                mixed[k] = mixed.get(k, 0.) + w * blend[r]
            row = mixed
        rows.append(row)
    width = max(len(r) for r in rows)
    I = np.zeros((len(rows), width), int)
    W = np.zeros((len(rows), width))
    for r, row in enumerate(rows):
        I[r, :len(row)], W[r, :len(row)] = list(row), list(row.values())
    I, W = neck_rig.limit(I, W, 8)
    report = dict(alignment=align_report, seam=seam["report"],
                  skeleton=dict(bones=len(names), removed=skeleton["removed"],
                                metahuman=[n for n, k in zip(names, skeleton["kind"]) if k != "anny"],
                                helper_parents={n: names[p] for n, p, k in zip(names, skeleton["parents"], skeleton["kind"]) if k == "helper"},
                                border_joints_not_in_body=sorted(unknown),
                                max_influences=int((W > 0).sum(1).max())))
    return dict(vertices=seam["vertices"], faces=seam["faces"], uv_corners=seam["uv_corners"],
                normals=seam["normals"], border=border, head_border=head_border, head_vertices=hv,
                head_matrix=head_matrix, names=names, parents=skeleton["parents"],
                matrices=skeleton["matrices"], lengths=skeleton["lengths"], kind=skeleton["kind"],
                indices=I, weights=W, report=report)


def skin(vertices, indices, weights, rest, posed):
    """Linear blend skinning: rest/posed are world 4x4 per bone."""
    mats = posed @ np.linalg.inv(rest)
    out = np.zeros_like(vertices)
    hom = np.concatenate([vertices, np.ones((len(vertices), 1))], 1)
    for k in range(indices.shape[1]):
        m = mats[indices[:, k]]
        out += weights[:, k:k + 1] * np.einsum("nij,nj->ni", m, hom)[:, :3]
    return out


def pose(names, parents, rest, local_rotations):
    """World posed matrices after rotating named bones about their own rest axes."""
    posed = rest.copy()
    for i in range(len(names)):
        p = parents[i]
        base = rest[i] if p < 0 else posed[p] @ np.linalg.inv(rest[p]) @ rest[i]
        if names[i] in local_rotations:
            r = np.eye(4)
            r[:3, :3] = local_rotations[names[i]]
            base = base @ r
        posed[i] = base
    return posed
