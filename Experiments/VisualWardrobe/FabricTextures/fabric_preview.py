#!/usr/bin/env python3
"""Перенос тайлов тканей на атласы одежды texture-kit-v1 и превью.

  python3 fabric_preview.py tiles TILES_DIR            # превью каждой ткани и общий лист
  python3 fabric_preview.py atlas TILES_DIR KIT_DIR OUT_DIR [--codes W09,W21]
  python3 fabric_preview.py garments OUT_DIR KIT_DIR    # рендер одежды из атласов

TILES_DIR — результат fabric_textures.py. KIT_DIR — распакованный
TRP-Garments-L-UV-v1.zip (layouts.json, UV/<код>, Meshes).
"""
import csv
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def load_tile(d, fid):
    p = os.path.join(d, fid, fid)
    alb = srgb_to_lin(np.asarray(Image.open(p + "_BaseColor.png"), np.float32) / 255)
    nrm = np.asarray(Image.open(p + "_Normal_DX.png"), np.float32) / 255 * 2 - 1
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    rough = np.asarray(Image.open(p + "_Roughness.png"), np.float32) / 255
    mk = None
    if os.path.exists(p + "_ColorMask.png"):
        mk = np.asarray(Image.open(p + "_ColorMask.png"), np.float32) / 255
    ao = None
    if os.path.exists(p + "_AO.png"):
        ao = np.asarray(Image.open(p + "_AO.png"), np.float32) / 255
    op = None
    if os.path.exists(p + "_Opacity.png"):
        op = np.asarray(Image.open(p + "_Opacity.png"), np.float32) / 255
    meta = json.load(open(os.path.join(d, fid, "material.json"), encoding="utf-8"))
    return dict(albedo=alb, normal=nrm, rough=rough, opacity=op, ao=ao, mask=mk), meta


class Pyramid:
    """MIP-пирамида периодического тайла: усреднение цвета и нормалей,
    рост шероховатости по Токсвигу, чтобы мелкий рельеф не мерцал."""

    def __init__(self, t, repeat_mm):
        self.repeat = repeat_mm
        self.N = t["albedo"].shape[0]
        lv = [dict(a=t["albedo"], n=t["normal"], r2=t["rough"] ** 2, o=t["opacity"], ao=t.get("ao"), mk=t.get("mask"))]
        while lv[-1]["a"].shape[0] > 8:
            p = lv[-1]

            def d(x):
                if x is None:
                    return None
                return 0.25 * (x[0::2, 0::2] + x[1::2, 0::2] + x[0::2, 1::2] + x[1::2, 1::2])
            lv.append(dict(a=d(p["a"]), n=d(p["n"]), r2=d(p["r2"]), o=d(p["o"]), ao=d(p["ao"]), mk=d(p["mk"])))
        for L in lv:
            ln = np.linalg.norm(L["n"], axis=-1)
            L["rough"] = np.sqrt(np.clip(L["r2"] + (1 - ln) / np.maximum(ln, 0.2), 0, 1))
            L["nn"] = L["n"] / np.maximum(ln, 1e-6)[..., None]
        self.lv = lv

    def _bilinear(self, img, cx, cy):
        h = img.shape[0]
        x0 = np.floor(cx).astype(np.int64)
        y0 = np.floor(cy).astype(np.int64)
        fx = (cx - x0)[..., None] if img.ndim == 3 else cx - x0
        fy = (cy - y0)[..., None] if img.ndim == 3 else cy - y0
        x0 %= h
        y0 %= h
        x1 = (x0 + 1) % h
        y1 = (y0 + 1) % h
        return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy)
                + img[y1, x0] * (1 - fx) * fy + img[y1, x1] * fx * fy)

    def sample(self, tmm_x, tmm_y, px_per_mm):
        """tmm — координаты в мм на ткани (x поперёк, y вдоль основы)."""
        dens = self.N / self.repeat
        lf = np.clip(np.log2(max(dens / px_per_mm, 1.0)), 0, len(self.lv) - 1)
        l0 = int(math.floor(lf))
        l1 = min(l0 + 1, len(self.lv) - 1)
        w = lf - l0
        out = {}
        for li, wt in ((l0, 1 - w), (l1, w)):
            if wt <= 0:
                continue
            L = self.lv[li]
            s = 2 ** li
            cx = tmm_x * dens / s - 0.5
            cy = tmm_y * dens / s - 0.5
            for k, src in (("albedo", "a"), ("normal", "nn"), ("rough", "rough"), ("opacity", "o"), ("ao", "ao"), ("mask", "mk")):
                if L[src] is None:
                    continue
                v = self._bilinear(L[src], cx, cy) * wt
                out[k] = out.get(k, 0) + v
        out["normal"] = out["normal"] / np.linalg.norm(out["normal"], axis=-1, keepdims=True)
        return out


# ---------------------------------------------------------------- освещение
LIGHTS = (((-0.45, -0.55, 0.70), 1.0), ((0.6, 0.25, 0.75), 0.30))  # основной и заполняющий свет


def shade(alb, n, rough, L=None, amb=0.20, kd=0.95, spec=1.0, sheen=0.0, ao=None):
    """GGX + бархатистый блеск ворса (распределение Charlie, как Cloth в UE)."""
    lights = LIGHTS if L is None else ((L, 1.0),)
    V = np.array([0, 0, 1], np.float32)
    ndv = np.clip(n[..., 2], 1e-3, 1)
    a = np.maximum(rough ** 2, 0.002)
    a2 = a * a
    fuzz = alb + (1 - alb) * 0.35
    occ = 1.0 if ao is None else ao[..., None]
    col = alb * amb * occ
    for Ld, I in lights:
        Ld = np.array(Ld, np.float32)
        Ld /= np.linalg.norm(Ld)
        H = (Ld + V) / np.linalg.norm(Ld + V)
        ndl = np.clip((n * Ld).sum(-1), 0, 1)
        ndh = np.clip((n * H).sum(-1), 0, 1)
        D = a2 / (np.pi * (ndh * ndh * (a2 - 1) + 1) ** 2)
        k = (rough + 1) ** 2 / 8
        G = (ndl / (ndl * (1 - k) + k)) * (ndv / (ndv * (1 - k) + k))
        F = 0.04 + 0.96 * (1 - max(float((H * V).sum()), 0)) ** 5
        sp = D * G * F / np.maximum(4 * ndl * ndv, 1e-3)
        c = alb * kd * ndl[..., None] * (1 - 0.5 * sheen) + spec * (sp * ndl)[..., None] * 2.2 * (1 - 0.6 * sheen)
        if sheen > 0:
            ar = np.maximum(rough, 0.3)
            sinh = np.sqrt(np.clip(1 - ndh * ndh, 1e-4, 1))
            Dc = (2 + 1 / ar) * sinh ** (1 / ar) / (2 * np.pi)
            Vc = 1 / (4 * (ndl + ndv - ndl * ndv) + 1e-3)
            c = c + sheen * fuzz * (Dc * Vc * ndl * np.pi)[..., None] * 1.3
        col = col + I * c
    return col


def tonemap(c):
    c = c / (1 + 0.15 * c)
    return (lin_to_srgb(c) * 255 + 0.5).astype(np.uint8)


BACKDROP_LIGHT = srgb_to_lin(np.array([0.85, 0.83, 0.80], np.float32))  # подложка под прозрачные ткани
BACKDROP_DARK = srgb_to_lin(np.array([0.16, 0.16, 0.18], np.float32))


def backdrop(alb):
    return BACKDROP_LIGHT if float(alb.mean()) < 0.1 else BACKDROP_DARK


def closeup(t, size=512, sheen=0.0):
    """Освещённый фрагмент тайла, верхний левый угол. Фрагмент всегда тот же в мм,
    что у тайла 2048: у 4096 берётся 1024 px и уменьшается до size."""
    k = max(1, t["albedo"].shape[0] // 2048)
    if k > 1:
        def dn(x):
            if x is None:
                return None
            c = x[:size * k, :size * k]
            sh = (size, k, size, k) + c.shape[2:]
            return c.reshape(sh).mean(axis=(1, 3))
        nn = dn(t["normal"])
        nn = nn / np.linalg.norm(nn, axis=-1, keepdims=True)
        t = dict(albedo=dn(t["albedo"]), normal=nn, rough=dn(t["rough"]), opacity=dn(t["opacity"]), ao=dn(t.get("ao")))
    s = slice(0, size)
    alb = t["albedo"][s, s]
    n = t["normal"][s, s]
    r = t["rough"][s, s]
    ao = None if t.get("ao") is None else t["ao"][s, s]
    col = shade(alb, n, r, sheen=sheen, ao=ao)
    if t["opacity"] is not None:
        o = t["opacity"][s, s][..., None]
        col = col * o + shade(np.broadcast_to(backdrop(alb), alb.shape), np.dstack([np.zeros_like(r), np.zeros_like(r), np.ones_like(r)]), np.full_like(r, 0.5)) * (1 - o) * 0.9
    return tonemap(col)


def sphere(pyr, size=512, radius_mm=60.0, sheen=0.0):
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    x = (xx + 0.5 - size / 2) / (size / 2)
    y = (yy + 0.5 - size / 2) / (size / 2)
    rr = x * x + y * y
    inside = rr < 1
    z = np.sqrt(np.clip(1 - rr, 0, 1))
    lon = np.arctan2(x, z)
    lat = np.arcsin(np.clip(y, -1, 1))
    smm = lon * radius_mm + 1000
    tmm = lat * radius_mm + 1000
    ppm = (size / 2) / radius_mm
    o = pyr.sample(smm, tmm, ppm)
    Ng = np.dstack([x, y, z])
    T = np.dstack([np.cos(lon), np.zeros_like(lon), -np.sin(lon)])
    B = np.dstack([-np.sin(lat) * np.sin(lon), np.cos(lat), -np.sin(lat) * np.cos(lon)])
    tn = o["normal"]
    n = tn[..., :1] * T + tn[..., 1:2] * B + tn[..., 2:3] * Ng
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    col = shade(o["albedo"], n, o["rough"], sheen=sheen, ao=o.get("ao"))
    if "opacity" in o:
        op = o["opacity"][..., None]
        under = shade(np.broadcast_to(backdrop(o["albedo"]), col.shape), Ng, np.full(x.shape, 0.5, np.float32))
        col = col * op + under * (1 - op) * 0.9
    bg = np.full_like(col, srgb_to_lin(0.93))
    a = np.clip((1 - np.sqrt(rr)) * size / 2, 0, 1)[..., None]
    col = col * a + bg * (1 - a)
    return tonemap(col)


def tiles_cmd(d):
    mats = json.load(open(os.path.join(d, "materials.json"), encoding="utf-8"))
    font = ImageFont.truetype(FONT, 26)
    small = ImageFont.truetype(FONT, 19)
    cells = []
    for m in mats:
        fid = m["fabric"]
        t, meta = load_tile(d, fid)
        pyr = Pyramid(t, meta["repeat_mm"][0])
        sh = meta.get("ue_cloth", {}).get("cloth", 0.0)
        c = Image.fromarray(closeup(t, 512, sh))
        s = Image.fromarray(sphere(pyr, 512, sheen=sh))
        pv = Image.new("RGB", (1024, 512 + 70), (238, 238, 238))
        pv.paste(c, (0, 70))
        pv.paste(s, (512, 70))
        dr = ImageDraw.Draw(pv)
        dr.text((16, 8), f"{meta['name']} · {fid}", font=font, fill=(30, 30, 30))
        crop_mm = 512 * max(1, meta["size_px"] // 2048) / meta["texel_per_mm"]
        dr.text((16, 40), f"{m['color_srgb']} · фрагмент {crop_mm:.1f} мм · шар Ø 120 мм · повтор {meta['repeat_mm'][0]} мм", font=small, fill=(90, 90, 90))
        pv.save(os.path.join(d, fid, f"{fid}_preview.png"), optimize=True)
        cells.append(pv)
        print(fid, "preview", flush=True)
    cols = 5
    rows = math.ceil(len(cells) / cols)
    sheet = Image.new("RGB", (cols * 1024 + (cols + 1) * 16, rows * 582 + (rows + 1) * 16), (250, 250, 250))
    for k, c in enumerate(cells):
        sheet.paste(c, (16 + (k % cols) * 1040, 16 + (k // cols) * 598))
    sheet.save(os.path.join(d, "preview_all.png"), optimize=True)
    sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS).save(os.path.join(d, "preview_all_small.jpg"), quality=88)


# ---------------------------------------------------------------- атласы
def dilate_labels(lab, steps):
    lab = lab.copy()
    for _ in range(steps):
        empty = lab == 0
        if not empty.any():
            break
        for sh, ax in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            s = np.roll(lab, sh, ax)
            fill = empty & (s > 0) & (lab == 0)
            lab[fill] = s[fill]
    return lab


def atlas_cmd(tiles, kit, out, codes=None, dilate=12):
    lay = {g["code"]: g for g in json.load(open(os.path.join(kit, "layouts.json"), encoding="utf-8"))}
    codes = codes or sorted(os.listdir(os.path.join(kit, "UV")))
    pyrs = {}
    report = []
    for code in codes:
        g = lay[code]
        ppm = g["px_per_mm"]
        parts = json.load(open(os.path.join(kit, "UV", code, "Parts.json"), encoding="utf-8"))
        P = np.asarray(Image.open(os.path.join(kit, "UV", code, "Parts.png")).convert("RGB"))
        S = P.shape[0]
        key = (P[..., 0].astype(np.int64) << 16) | (P[..., 1].astype(np.int64) << 8) | P[..., 2]
        lab = np.zeros(P.shape[:2], np.int32)
        names = []
        for k, p in enumerate(parts, 1):
            c = int(p["color"][1:], 16)
            lab[key == c] = k
            names.append(p["part"])
        lab = dilate_labels(lab, dilate)
        alb = np.zeros((S, S, 3), np.float32)
        nrm = np.zeros((S, S, 3), np.float32)
        nrm[..., 2] = 1
        rgh = np.zeros((S, S), np.float32)
        opa = np.ones((S, S), np.float32)
        aom = np.ones((S, S), np.float32)
        msk = np.full((S, S), 0.5, np.float32)  # ColorMask хранит маску / 2
        has_op = False
        sheens = {}
        colors = {}
        fabrics = set()
        for k, name in enumerate(names, 1):
            part = g["parts"][name]
            fid = part["fabric"]
            fabrics.add(fid)
            if fid not in pyrs:
                t, meta = load_tile(tiles, fid)
                pyrs[fid] = Pyramid(t, meta["repeat_mm"][0])
                pyrs[fid].sheen = meta.get("ue_cloth", {}).get("cloth", 0.0)
                pyrs[fid].color = meta["color_srgb"]
            sheens[fid] = pyrs[fid].sheen
            colors[fid] = pyrs[fid].color
            pyr = pyrs[fid]
            ys, xs = np.nonzero(lab == k)
            ox, oy = part["origin_px"]
            mx = (xs + 0.5 - ox) / ppm
            my = (ys + 0.5 - oy) / ppm
            gx, gy = part["grain"]
            gl = math.hypot(gx, gy) or 1.0
            gx, gy = gx / gl, gy / gl
            # ткань: y — вдоль долевой, x — перпендикуляр (поворот без отражения)
            px_, py_ = gy, -gx
            tx = mx * px_ + my * py_
            ty = mx * gx + my * gy
            o = pyr.sample(tx + 500.0, ty + 500.0, ppm)
            tn = o["normal"]
            # нормаль обратно в оси атласа: Mᵀ · n
            ax_ = tn[:, 0] * px_ + tn[:, 1] * gx
            ay_ = tn[:, 0] * py_ + tn[:, 1] * gy
            alb[ys, xs] = o["albedo"]
            nrm[ys, xs] = np.stack([ax_, ay_, tn[:, 2]], -1)
            rgh[ys, xs] = o["rough"]
            if "ao" in o:
                aom[ys, xs] = o["ao"]
            if "mask" in o:
                msk[ys, xs] = o["mask"]
            if "opacity" in o:
                opa[ys, xs] = o["opacity"]
                has_op = True
        empty = lab == 0
        # вне деталей и полосы расширения — средние значения, без рисунка
        if (~empty).any():
            alb[empty] = alb[~empty].mean(0)
            rgh[empty] = rgh[~empty].mean()
        os.makedirs(out, exist_ok=True)
        p = os.path.join(out, f"{code}_L")
        Image.fromarray((lin_to_srgb(alb) * 255 + 0.5).astype(np.uint8)).save(p + "_BaseColor.png")
        nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
        Image.fromarray(((nrm * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)).save(p + "_Normal_DX.png")
        Image.fromarray((rgh * 255 + 0.5).astype(np.uint8)).save(p + "_Roughness.png")
        Image.fromarray((aom * 255 + 0.5).astype(np.uint8)).save(p + "_AO.png")
        if (~empty).any():
            msk[empty] = msk[~empty].mean()
        Image.fromarray((msk * 255 + 0.5).astype(np.uint8)).save(p + "_ColorMask.png")
        if has_op:
            Image.fromarray((opa * 255 + 0.5).astype(np.uint8)).save(p + "_Opacity.png")
        # масштаб внутри фасона общий, поэтому бесшовный тайл ложится на UV0 простым множителем
        tiling = {fid: round(S / ppm / json.load(open(os.path.join(tiles, fid, "material.json")))["repeat_mm"][0], 4) for fid in sorted(fabrics)}
        rotated = sorted(n for n in names if tuple(g["parts"][n]["grain"]) not in ((0.0, 1.0), (-0.0, 1.0)))
        report.append(dict(code=code, name=g["name"], fabrics=sorted(fabrics), px_per_mm=round(ppm, 4), dilate_px=dilate,
                           opacity=has_op, tile_uv_scale=tiling, parts_grain_rotated=rotated, cloth=sheens, color_srgb=colors))
        print(code, "atlas", flush=True)
    with open(os.path.join(out, "atlases.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- рендер одежды
def load_obj(path):
    V, VT, VN, F = [], [], [], []
    for line in open(path):
        if line.startswith("v "):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("vt "):
            VT.append([float(x) for x in line.split()[1:3]])
        elif line.startswith("vn "):
            VN.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("f "):
            idx = [tuple(int(t) - 1 if t else -1 for t in (c.split("/") + ["", ""])[:3]) for c in line.split()[1:]]
            for k in range(1, len(idx) - 1):
                F.append((idx[0], idx[k], idx[k + 1]))
    F = np.array(F)  # (T,3,3) v/vt/vn
    return np.array(V, np.float32), np.array(VT, np.float32), np.array(VN, np.float32) if VN else None, F


def render_mesh(obj, maps, size=900, yaw=0.0):
    V, VT, VN, F = load_obj(obj)
    c, s = math.cos(yaw), math.sin(yaw)
    Rm = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float32)
    Vr = V @ Rm.T
    lo = Vr.min(0)
    hi = Vr.max(0)
    ctr = (lo + hi) / 2
    scale = 0.86 * size / max(hi[0] - lo[0], hi[1] - lo[1])
    sx = (Vr[:, 0] - ctr[0]) * scale + size / 2
    sy = -(Vr[:, 1] - ctr[1]) * scale + size / 2
    sz = Vr[:, 2]
    zbuf = np.full((size, size), -1e9, np.float32)
    tri = np.full((size, size), -1, np.int64)
    bw = np.zeros((size, size, 3), np.float32)
    vi = F[:, :, 0]
    P = np.stack([sx[vi], sy[vi], sz[vi]], -1)  # T,3,3
    for t in range(len(F)):
        p = P[t]
        x0, x1 = int(max(0, np.floor(p[:, 0].min()))), int(min(size - 1, np.ceil(p[:, 0].max())))
        y0, y1 = int(max(0, np.floor(p[:, 1].min()))), int(min(size - 1, np.ceil(p[:, 1].max())))
        if x1 < x0 or y1 < y0:
            continue
        yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1].astype(np.float32) + 0.5
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        w0 = ((by - cy) * (xx - cx) + (cx - bx) * (yy - cy)) / den
        w1 = ((cy - ay) * (xx - cx) + (ax - cx) * (yy - cy)) / den
        w2 = 1 - w0 - w1
        m = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not m.any():
            continue
        z = w0 * az + w1 * bz + w2 * cz
        zb = zbuf[y0:y1 + 1, x0:x1 + 1]
        upd = m & (z > zb)
        zb[upd] = z[upd]
        tri[y0:y1 + 1, x0:x1 + 1][upd] = t
        bw[y0:y1 + 1, x0:x1 + 1][upd] = np.stack([w0, w1, w2], -1)[upd]
    hit = tri >= 0
    ti = tri[hit]
    w = bw[hit]
    tv = F[ti]  # n,3,3
    uv = (VT[tv[:, :, 1]] * w[..., None]).sum(1)
    if VN is not None and (tv[:, :, 2] >= 0).all():
        nn = (VN[tv[:, :, 2]] * w[..., None]).sum(1) @ Rm.T
    else:
        a, b, cc = Vr[tv[:, 0, 0]], Vr[tv[:, 1, 0]], Vr[tv[:, 2, 0]]
        nn = np.cross(b - a, cc - a)
    nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
    # касательные по треугольнику (U, −V как оси изображения)
    p0, p1, p2 = Vr[tv[:, 0, 0]], Vr[tv[:, 1, 0]], Vr[tv[:, 2, 0]]
    t0, t1, t2 = VT[tv[:, 0, 1]], VT[tv[:, 1, 1]], VT[tv[:, 2, 1]]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = t1 - t0, t2 - t0
    r = 1.0 / np.where(np.abs(d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]) < 1e-12, 1e-12, d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1])
    Tg = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r[:, None]
    Bg = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r[:, None]  # +V
    Tg -= nn * (Tg * nn).sum(-1, keepdims=True)
    Tg /= np.linalg.norm(Tg, axis=-1, keepdims=True) + 1e-12
    Bd = -Bg  # DirectX: +Y = −V (вниз по изображению)
    Bd -= nn * (Bd * nn).sum(-1, keepdims=True)
    Bd /= np.linalg.norm(Bd, axis=-1, keepdims=True) + 1e-12
    S = maps["albedo"].shape[0]
    px = np.clip(uv[:, 0] * S, 0, S - 1).astype(np.int64)
    py = np.clip((1 - uv[:, 1]) * S, 0, S - 1).astype(np.int64)
    alb = maps["albedo"][py, px]
    tn = maps["normal"][py, px]
    rg = maps["rough"][py, px]
    ao = maps["ao"][py, px] if "ao" in maps else None
    n = tn[:, :1] * Tg + tn[:, 1:2] * Bd + tn[:, 2:3] * nn
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    # двусторонность: изнанку разворачиваем к камере
    flip = n[:, 2] < 0
    n[flip] *= -1
    # экранные оси: y вниз
    n_s = n * np.array([1, -1, 1], np.float32)
    col = shade(alb, n_s, rg, amb=0.24, sheen=maps.get("sheen", 0.0), ao=ao)
    img = np.full((size, size, 3), srgb_to_lin(0.94), np.float32)
    img[hit] = col
    return tonemap(img)


def garments_cmd(out, kit):
    font = ImageFont.truetype(FONT, 28)
    rep = json.load(open(os.path.join(out, "atlases.json"), encoding="utf-8"))
    panels = []
    for g in rep:
        code = g["code"]
        p = os.path.join(out, f"{code}_L")
        S = 4096
        alb = srgb_to_lin(np.asarray(Image.open(p + "_BaseColor.png"), np.float32) / 255)
        nr = np.asarray(Image.open(p + "_Normal_DX.png"), np.float32) / 255 * 2 - 1
        nr /= np.linalg.norm(nr, axis=-1, keepdims=True)
        rg = np.asarray(Image.open(p + "_Roughness.png"), np.float32) / 255
        ao = np.asarray(Image.open(p + "_AO.png"), np.float32) / 255
        maps = dict(albedo=alb, normal=nr, rough=rg, ao=ao, sheen=max(g.get("cloth", {}).values(), default=0.0))
        fig = "T" if code == "W49" else "S"  # на B юбка W49 сползла
        obj = os.path.join(kit, "Meshes", f"{code}_L_Anny_{fig}.obj")
        # рендер вдвое крупнее и уменьшение — без муара от мелкого рельефа
        front = np.asarray(Image.fromarray(render_mesh(obj, maps, 1800, 0.0)).resize((900, 900), Image.LANCZOS))
        back = np.asarray(Image.fromarray(render_mesh(obj, maps, 1800, math.pi)).resize((900, 900), Image.LANCZOS))
        pv = Image.new("RGB", (1800, 960), (240, 240, 240))
        pv.paste(Image.fromarray(front), (0, 60))
        pv.paste(Image.fromarray(back), (900, 60))
        ImageDraw.Draw(pv).text((20, 14), f"{code} · {g['name']} · {', '.join(g['fabrics'])} · Anny {fig}, перед и спинка", font=font, fill=(30, 30, 30))
        pv.save(p + "_preview.png", optimize=True)
        panels.append(pv)
        print(code, "render", flush=True)
    sheet = Image.new("RGB", (1800, 960 * len(panels)), (240, 240, 240))
    for k, pv in enumerate(panels):
        sheet.paste(pv, (0, 960 * k))
    sheet.save(os.path.join(out, "preview_garments.png"), optimize=True)
    sheet.resize((900, 480 * len(panels)), Image.LANCZOS).save(os.path.join(out, "preview_garments_small.jpg"), quality=88)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "tiles":
        tiles_cmd(sys.argv[2])
    elif cmd == "atlas":
        codes = None
        if "--codes" in sys.argv:
            codes = sys.argv[sys.argv.index("--codes") + 1].split(",")
        atlas_cmd(sys.argv[2], sys.argv[3], sys.argv[4], codes)
    elif cmd == "garments":
        garments_cmd(sys.argv[2], sys.argv[3])
