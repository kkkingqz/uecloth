"""Fit the neck of a headless Anny body to the lower border of a MetaHuman head.

The head is never changed: its DNA must keep matching its vertices. Only Anny
moves. Steps:
1. Find the open neck border of the head mesh (the lowest boundary loop).
2. Build a neck axis from that border: centre, plane normal pointing to the head.
3. Cut Anny cut_below_m under the border, splitting triangles exactly.
4. Move the cut border right under the head border (by angle or proximity) and
   spread that shift into the band below with a smooth falloff.
5. Copy the head border vertices into the body and stitch a thin strip from
   the cut up to them. Both meshes then share exact border positions.
6. Give the shared border the head's own normals and blend them into the band,
   so shading carries across the seam.

All lengths are metres in one common frame. Pure NumPy.
"""
import numpy as np

import meshtools as mt


def _frame(points, towards):
    c = points.mean(0)
    _, _, vt = np.linalg.svd(points - c)
    a = vt[2] if np.dot(vt[2], towards - c) > 0 else -vt[2]
    e1 = np.cross(a, [0., 0., 1.] if abs(a[2]) < .9 else [1., 0., 0.])
    e1 /= np.linalg.norm(e1)
    return c, a, e1, np.cross(a, e1)


def cylindrical(p, frame):
    c, a, e1, e2 = frame
    d = p - c
    h = d @ a
    x, y = d @ e1, d @ e2
    return h, np.arctan2(y, x), np.hypot(x, y)


def ray_hits(loop_xyz, frame, theta):
    """Point on the closed polyline where the half-plane at each angle cuts it.

    Returns the points and, for every point, the segment index and the
    fraction along it. The loop must wind once around the axis.
    """
    c, a, e1, e2 = frame
    d = loop_xyz - c
    q = np.stack([d @ e1, d @ e2], 1)
    q0, q1 = q, np.roll(q, -1, 0)
    out = np.empty((len(theta), 3))
    seg = np.empty(len(theta), int)
    frac = np.empty(len(theta))
    for k, t in enumerate(np.atleast_1d(theta)):
        ray = np.array([np.cos(t), np.sin(t)])
        edge = q1 - q0
        det = ray[0] * edge[:, 1] - ray[1] * edge[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            dist = (q0[:, 0] * edge[:, 1] - q0[:, 1] * edge[:, 0]) / det
            s = (q0[:, 0] * ray[1] - q0[:, 1] * ray[0]) / det
        ok = (dist > 0) & (s >= -1e-9) & (s <= 1 + 1e-9)
        if not ok.any():
            raise ValueError(f"No border point at angle {np.degrees(t):.1f} deg")
        i = np.flatnonzero(ok)[np.argmin(dist[ok])]
        s_i = float(np.clip(s[i], 0, 1))
        seg[k], frac[k] = i, s_i
        out[k] = loop_xyz[i] * (1 - s_i) + np.roll(loop_xyz, -1, 0)[i] * s_i
    return out, seg, frac


def _winds_once(theta, backtrack_deg=3.):
    """True if the loop goes once around the axis, allowing small local backtracks."""
    step = np.angle(np.exp(1j * (np.roll(theta, -1) - theta)))
    if abs(abs(step.sum()) - 2 * np.pi) > 1e-6:
        return False
    return bool((step * np.sign(step.sum()) > -np.radians(backtrack_deg)).all())


def neck_border(head_v, head_f):
    """The neck opening of the head mesh: the boundary loop lowest along the head's axis."""
    loops = mt.boundary_loops(head_f)
    if not loops:
        raise ValueError("Head mesh has no open border")
    top = head_v.mean(0)
    scored = []
    for loop in loops:
        centre = head_v[loop].mean(0)
        scored.append((np.linalg.norm(head_v[loop] - centre, axis=1).mean() * len(loop) ** .5, loop))
    # The neck opening is by far the widest loop with the most vertices
    # (eye and mouth openings, if any, are small).
    loop = max(scored, key=lambda s: s[0])[1]
    return loop, _frame(head_v[loop], top)


def closest_on_loop(points, loop_xyz, chunk=1024):
    """Closest point on a closed polyline: point, segment index and fraction."""
    p0, p1 = loop_xyz, np.roll(loop_xyz, -1, 0)
    e = p1 - p0
    ee = np.maximum((e * e).sum(1), 1e-30)
    out = np.empty((len(points), 3))
    seg = np.empty(len(points), int)
    frac = np.empty(len(points))
    for k in range(0, len(points), chunk):
        p = points[k:k + chunk, None]
        s = np.clip(((p - p0) * e).sum(-1) / ee, 0, 1)
        q = p0 + s[..., None] * e
        j = np.linalg.norm(p - q, axis=-1).argmin(1)
        rows = np.arange(len(j))
        out[k:k + chunk], seg[k:k + chunk], frac[k:k + chunk] = q[rows, j], j, s[rows, j]
    return out, seg, frac


def polyline_gap(a, b, samples=8):
    """Largest distance from points along closed polyline a to closed polyline b."""
    t = np.linspace(0, 1, samples, endpoint=False)[:, None, None]
    pts = (a[None] * (1 - t) + np.roll(a, -1, 0)[None] * t).reshape(-1, 3)
    p0, p1 = b, np.roll(b, -1, 0)
    e = p1 - p0
    best = np.full(len(pts), np.inf)
    for start in range(0, len(pts), 2048):
        p = pts[start:start + 2048, None]
        s = np.clip(((p - p0) * e).sum(-1) / (e * e).sum(-1), 0, 1)
        d = np.linalg.norm(p - (p0 + s[..., None] * e), axis=-1).min(1)
        best[start:start + 2048] = d
    return float(best.max())


def _clip(body_v, body_f, phi, body_uv_corners):
    """Keep the part of the surface with phi <= 0, splitting triangles on phi = 0.

    Every output vertex is (1 - t) * V[a] + t * V[b] of two input vertices,
    so weights and other per-vertex data can be carried over exactly.
    """
    src_a, src_b, src_t, faces, uvs = [], [], [], [], []
    original, on_edge = {}, {}

    def vertex(i):
        if i not in original:
            original[i] = len(src_a)
            src_a.append(i), src_b.append(i), src_t.append(0.)
        return original[i]

    def cut(i, j):
        key = (min(i, j), max(i, j))
        if key not in on_edge:
            a, b = key
            on_edge[key] = len(src_a)
            src_a.append(a), src_b.append(b), src_t.append(phi[a] / (phi[a] - phi[b]))
        k = on_edge[key]
        return k, (src_t[k] if src_a[k] == i else 1 - src_t[k])

    for fi, tri in enumerate(body_f):
        p = phi[tri]
        if (p <= 0).all():
            faces.append([vertex(i) for i in tri])
            uvs.append(body_uv_corners[fi])
            continue
        if (p >= 0).all():
            continue
        poly, polyuv = [], []
        for k in range(3):
            i, j = tri[k], tri[(k + 1) % 3]
            ui, uj = body_uv_corners[fi][k], body_uv_corners[fi][(k + 1) % 3]
            if phi[i] <= 0:
                poly.append(vertex(i)), polyuv.append(ui)
            if (phi[i] < 0 < phi[j]) or (phi[j] < 0 < phi[i]):
                n, t = cut(i, j)
                poly.append(n), polyuv.append(ui * (1 - t) + uj * t)
        for k in range(1, len(poly) - 1):
            faces.append([poly[0], poly[k], poly[k + 1]])
            uvs.append(np.array([polyuv[0], polyuv[k], polyuv[k + 1]]))
    src_a, src_b, src_t = np.array(src_a), np.array(src_b), np.array(src_t)
    v = body_v[src_a] * (1 - src_t[:, None]) + body_v[src_b] * src_t[:, None]
    return v, np.array(faces), src_a, src_b, src_t, np.array(uvs)


def _collapse_short(v, f, ring, uv, min_edge, remove_ears=False, ring_edge=0.):
    """Merge inner vertices that sit closer than min_edge to the cut border into it.

    The cut makes slivers next to vertices just under the cut line; they fold
    as soon as the border moves. The border vertex stays where it is.
    """
    on_ring = np.zeros(len(v), bool)
    on_ring[ring] = True
    target = np.arange(len(v))
    edges = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1), axis=0)
    length = np.linalg.norm(v[edges[:, 0]] - v[edges[:, 1]], axis=1)
    collapsed = 0
    for (i, j), d in sorted(zip(edges.tolist(), length), key=lambda x: x[1]):
        if on_ring[i] and on_ring[j]:
            if d >= ring_edge:
                continue
            inner, keep = j, i
        elif d >= min_edge or on_ring[i] == on_ring[j]:
            continue
        else:
            inner, keep = (j, i) if on_ring[i] else (i, j)
        if target[inner] != inner or target[keep] != keep:
            continue
        trial = np.where(f == inner, keep, f)
        good = (trial[:, 0] != trial[:, 1]) & (trial[:, 1] != trial[:, 2]) & (trial[:, 0] != trial[:, 2])
        try:
            loops = mt.boundary_loops(trial[good])
        except ValueError:
            continue
        if len(loops) != 1:
            continue
        f, uv = trial[good], uv[good]
        target[inner] = keep
        collapsed += 1
    # Ears: triangles with all three corners on the cut border. Once the border
    # lies on the head's curve they become slivers of any orientation.
    while remove_ears:
        loops = mt.boundary_loops(f)
        border = np.zeros(len(v), bool)
        border[loops[0]] = True
        ears = np.flatnonzero(border[f].all(1))
        removed = False
        for e in ears:
            trial = np.delete(f, e, 0)
            try:
                ok = len(mt.boundary_loops(trial)) == 1
            except ValueError:
                ok = False
            if ok:
                f, uv = trial, np.delete(uv, e, 0)
                collapsed += 1
                removed = True
                break
        if not removed:
            break
    v2, f2, used = mt.compact(v, f, np.ones(len(f), bool))
    return v2, f2, used, uv, collapsed


def _arc(points):
    seg = np.linalg.norm(np.roll(points, -1, 0) - points, axis=1)
    return np.concatenate([[0.], np.cumsum(seg)]) / seg.sum()


def fit(body_v, body_f, head_v, head_f, body_uv_corners=None, cut_below_m=.004, falloff_m=.03,
        snap_m=.0015, min_edge_m=0., ring_edge_m=.001, radial=False):
    """Return the headless, fitted Anny body and a report. Head arrays are read only.

    body_uv_corners: optional (F, 3, 2) UVs per triangle corner; carried through the cut.
    radial: preserve the angle and height of each vertex when fitting a wide neck.
    """
    head_v.setflags(write=False)
    loop, frame = neck_border(head_v, head_f)
    border = head_v[loop]
    hb, tb, rb = cylindrical(border, frame)
    if not _winds_once(tb):
        raise ValueError("Head neck border is not star-shaped around its axis")
    head_n = mt.vertex_normals(head_v, head_f)[loop]
    h, t, r = cylindrical(body_v, frame)
    near = (r < 2.0 * rb.max()) & (h > hb.min() - .12)
    # Height above the closest point of the head border (robust where the neck
    # is not round, e.g. under a full chin).
    border_near, _, _ = closest_on_loop(body_v[near], border)
    phi = np.full(len(body_v), -1.)
    phi[near] = h[near] - (cylindrical(border_near, frame)[0] - cut_below_m)
    # No vertex sits exactly on the cut: that would pinch the border. Near ones stay.
    phi[np.abs(phi) < snap_m] = -snap_m
    if body_uv_corners is None:
        body_uv_corners = np.zeros((len(body_f), 3, 2))
    v, f, sa, sb, st, uv = _clip(body_v, body_f, phi, body_uv_corners)
    labels = mt.components(len(v), f)
    main = np.bincount(labels).argmax()
    keep = labels[f[:, 0]] == main
    if not keep.all():
        uv = uv[keep]
        v, f, old = mt.compact(v, f, keep)
        sa, sb, st = sa[old], sb[old], st[old]
    loops = mt.boundary_loops(f)
    if len(loops) != 1:
        raise ValueError(f"Cut left {len(loops)} open borders on the body, expected one")
    v, f, keep_v, uv, collapsed = _collapse_short(v, f, loops[0], uv, min_edge_m, ring_edge=ring_edge_m)
    sa, sb, st = sa[keep_v], sb[keep_v], st[keep_v]
    loops = mt.boundary_loops(f)
    if len(loops) != 1:
        raise ValueError("Short-edge clean-up broke the cut border")
    ring = loops[0]
    hv, tv, rv = cylindrical(v, frame)
    if not _winds_once(tv[ring]):
        raise ValueError("Anny neck border does not wind once around the head axis")
    # Same direction around the axis as the head border.
    head_dir = np.sign(np.angle(np.exp(1j * (np.roll(tb, -1) - tb))).sum())
    ring_dir = np.sign(np.angle(np.exp(1j * (np.roll(tv[ring], -1) - tv[ring]))).sum())
    if head_dir != ring_dir:
        ring = ring[::-1]
    c, a = frame[0], frame[1]
    # Where the cut should be: cut_below_m under the head border, continuing the
    # head surface downwards (across the border, in the head's tangent plane).
    tangent = np.roll(border, -1, 0) - np.roll(border, 1, 0)
    down = np.cross(tangent, head_n)
    down *= -np.sign(down @ a)[:, None]
    down -= (down * head_n).sum(1, keepdims=True) * head_n
    down /= np.linalg.norm(down, axis=1, keepdims=True)
    under = border + cut_below_m * down
    # Fade the displacement out with distance from the cut.
    ring_xyz = v[ring]
    near_body = np.flatnonzero(np.linalg.norm(v - c, axis=1) < falloff_m + 2.5 * rb.max())
    d = np.linalg.norm(v[near_body, None] - ring_xyz[None], axis=2)
    nearest4 = np.argsort(d, axis=1)[:, :4]
    dist4 = np.take_along_axis(d, nearest4, 1)
    band = np.zeros(len(v), bool)
    reach = dist4[:, 0] < falloff_m
    band[near_body[reach]] = True
    band[ring] = True
    x = np.clip(1 - dist4[reach, 0] / falloff_m, 0, 1)
    band_w = np.zeros(len(v))
    band_w[near_body[reach]] = x * x * (3 - 2 * x)
    band_w[ring] = 1.
    weight = band_w[band]
    band_shift = np.zeros_like(v)
    if radial:
        # Closest points can reverse the order of neighbouring cut vertices.
        # Intersect the target curve at each vertex's own azimuth instead.
        target, _, _ = ray_hits(under, frame, tv[band])
        delta = target - v[band]
        band_shift[band] = delta - np.outer(delta @ a, a)
        shift = band_shift[ring]
        residual = 0.
    else:
        wanted, _, _ = closest_on_loop(ring_xyz, under)
        raw = wanted - ring_xyz
        kernel = np.exp(-.5 * (np.arange(-4, 5) / 1.5) ** 2)
        kernel /= kernel.sum()
        shift = sum(w * np.roll(raw, k, 0) for k, w in zip(range(-4, 5), kernel))
        residual = float(np.linalg.norm(raw - shift, axis=1).max())
        inv = 1 / np.maximum(dist4, 1e-6)
        inv /= inv.sum(1, keepdims=True)
        band_shift[near_body] = (shift[nearest4] * inv[:, :, None]).sum(1)
        band_shift[ring] = shift
    nearest_ring = np.zeros(len(v), int)
    nearest_ring[near_body] = nearest4[:, 0]
    nearest_ring[ring] = np.arange(len(ring))
    before = mt.face_normals(v, f)
    v = v.copy()
    v[band] += weight[:, None] * band_shift[band]
    moved = band
    after = mt.face_normals(v, f)
    touched = moved[f].any(1)
    dots = (before * after).sum(1)[touched]

    # Bridge: copy the head border vertices into the body and stitch a strip from
    # the cut border up to them, so both meshes share exact border positions.
    n_body = len(v)
    new = np.arange(n_body, n_body + len(loop))
    v = np.concatenate([v, border])
    def unwrap(theta, start):
        t = np.mod((theta - start) * head_dir, 2 * np.pi)
        t[0] = 0. if t[0] > np.pi else t[0]
        return np.maximum.accumulate(t)

    # Start the cut border at its last vertex before the head border's start.
    ring = np.roll(ring, -int(np.argmin(np.mod((tb[0] - tv[ring]) * head_dir, 2 * np.pi))))
    s_h = np.concatenate([unwrap(tb, tb[0]), [2 * np.pi]])
    s_r = np.concatenate([unwrap(cylindrical(v[ring], frame)[1], tb[0]), [2 * np.pi]])
    ring_c = np.concatenate([ring, ring[:1]])
    seg_r = np.clip(np.searchsorted(s_r, s_h[:-1], side="right") - 1, 0, len(ring) - 1)
    f_r = np.clip((s_h[:-1] - s_r[seg_r]) / np.maximum(s_r[seg_r + 1] - s_r[seg_r], 1e-12), 0, 1)
    strip, i, j = [], 0, 0
    nr, nh = len(ring), len(loop)
    # Shortest-diagonal zipper from aligned starts: robust to small backtracks.
    while i < nr or j < nh:
        if i < nr and j < nh:
            advance_ring = (np.linalg.norm(v[ring_c[i + 1]] - v[new[j % nh]])
                            <= np.linalg.norm(v[ring_c[i]] - v[new[(j + 1) % nh]]))
        else:
            advance_ring = i < nr
        if advance_ring:
            strip.append([ring_c[i], ring_c[i + 1], new[j % nh]])
            i += 1
        else:
            strip.append([ring_c[i % nr], new[(j + 1) % nh], new[j % nh]])
            j += 1
    strip = np.array(strip)
    sn = mt.face_normals(v, strip)
    centre = (v[strip].mean(1) - c)
    outward = centre - np.outer(centre @ a, a)
    if ((sn * outward).sum(1) > 0).mean() < .5:
        strip = strip[:, ::-1]
    flipped_strip = int(((mt.face_normals(v, strip) * outward).sum(1) <= 0).sum())
    f = np.concatenate([f, strip])
    # Sources: up to four input vertices with weights, for skin weights and UVs.
    src_idx = np.stack([sa, sb, sa, sa], 1)
    src_w = np.stack([1 - st, st, 0 * st, 0 * st], 1)
    ka, kb = ring_c[seg_r], ring_c[seg_r + 1]
    new_idx = np.concatenate([src_idx[ka][:, :2], src_idx[kb][:, :2]], 1)
    new_w = np.concatenate([src_w[ka][:, :2] * (1 - f_r[:, None]), src_w[kb][:, :2] * f_r[:, None]], 1)
    src_idx, src_w = np.concatenate([src_idx, new_idx]), np.concatenate([src_w, new_w])
    corner_uv = np.zeros((n_body, 2))
    corner_uv[f[:len(uv)].ravel()] = uv.reshape(-1, 2)
    new_uv = corner_uv[ka] * (1 - f_r[:, None]) + corner_uv[kb] * f_r[:, None]
    corner_uv = np.concatenate([corner_uv, new_uv])
    uv = np.concatenate([uv, corner_uv[strip]])
    # Normals: exact head normals on the shared border, blended down over the band.
    _, seg_n, frac_n = closest_on_loop(v[ring], border)
    closed_n = np.concatenate([head_n, head_n[:1]])
    ring_n = closed_n[seg_n] * (1 - frac_n[:, None]) + closed_n[seg_n + 1] * frac_n[:, None]
    ring_n /= np.linalg.norm(ring_n, axis=1, keepdims=True)
    normals = mt.vertex_normals(v, f)
    own_ring_n = normals[ring].copy()
    # Kink across the seam: head triangle against body strip triangle on each border edge.
    head_fn = mt.face_normals(head_v, head_f)
    edge_face = {}
    for fi, tri in enumerate(head_f):
        for k in range(3):
            edge_face[(tri[k], tri[(k + 1) % 3])] = fi
    strip_fn = mt.face_normals(v, strip)
    strip_face = {}
    for fi, tri in enumerate(strip):
        for k in range(3):
            strip_face[frozenset((tri[k], tri[(k + 1) % 3]))] = fi
    kinks = []
    for j in range(len(loop)):
        a0, a1 = loop[j], loop[(j + 1) % len(loop)]
        hf_i = edge_face.get((a0, a1), edge_face.get((a1, a0)))
        sf_i = strip_face.get(frozenset((new[j], new[(j + 1) % len(loop)])))
        if hf_i is not None and sf_i is not None:
            kinks.append(np.degrees(np.arccos(np.clip(head_fn[hf_i] @ strip_fn[sf_i], -1, 1))))
    kinks = np.array(kinks)
    normals[new] = head_n
    band_ids = np.flatnonzero(band)
    normals[band_ids] = normals[band_ids] * (1 - weight[:, None]) + ring_n[nearest_ring[band_ids]] * weight[:, None]
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    loops_after = mt.boundary_loops(f)
    report = dict(
        head_border_vertices=int(len(loop)), anny_cut_vertices=int(len(ring)),
        body_vertices_out=int(len(v)), strip_triangles=int(len(strip)), cleanup_edits=collapsed,
        border_height_span_mm=round(float(np.ptp(hb)) * 1000, 2),
        max_shift_mm=round(float(np.linalg.norm(shift, axis=1).max()) * 1000, 2),
        mean_shift_mm=round(float(np.linalg.norm(shift, axis=1).mean()) * 1000, 2),
        band_vertices=int(band.sum()), cut_smoothing_max_mm=round(residual * 1000, 3),
        border_position_error_mm=round(float(np.abs(v[new] - border).max()) * 1000, 6),
        open_borders_after=len(loops_after),
        flipped_triangles=int((dots < 0).sum()) + flipped_strip, min_normal_dot=round(float(dots.min()), 4),
        seam_kink_median_deg=round(float(np.median(kinks)), 1), seam_kink_max_deg=round(float(kinks.max()), 1),
        seam_kink_p95_deg=round(float(np.percentile(kinks, 95)), 1), seam_edges_over_20deg=int((kinks > 20).sum()),
        seam_edges_checked=int(len(kinks)),
        cut_normal_override_max_deg=round(float(np.degrees(np.arccos(np.clip((own_ring_n * ring_n).sum(1), -1, 1))).max()), 1),
        cut_below_mm=cut_below_m * 1000, falloff_mm=falloff_m * 1000)
    return dict(vertices=v, faces=f, src_idx=src_idx, src_w=src_w, uv_corners=uv, normals=normals,
                border_vertices=new, ring=ring, head_border=loop, frame=frame, report=report)
