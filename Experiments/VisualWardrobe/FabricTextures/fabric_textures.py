#!/usr/bin/env python3
"""Бесшовные PBR-текстуры тканей без принтов: один материал — один цвет.

Рельеф строится процедурно по конструкции ткани из fabrics.json
(полотняное, саржа, атлас, кулирная гладь, ластик, интерлок, трико,
сетка, кружево, экокожа). Нужны только NumPy и Pillow.

Запуск: python3 fabric_textures.py OUT_DIR [--size 2048] [--only id,id]
Для каждой ткани пишет OUT_DIR/<id>/<id>_{BaseColor,Normal_DX,Roughness,Height[,Opacity]}.png
и material.json. Тайл квадратный, повтор repeat_mm × repeat_mm,
основа (долевая, петельные столбики) идёт вдоль вертикали изображения.
"""
import argparse
import json
import math
import os

import numpy as np
from PIL import Image

# ---------------------------------------------------------------- материалы
# color — единственный цвет ткани (sRGB). repeat — физический размер тайла, мм.
# rough — средняя шероховатость. hmm — высота рельефа в мм на единицу поля.
MATERIALS = {
    "challis":       dict(color="#C98B86", repeat=25, rough=0.60, kind="weave", weave="plain", warp=30, weft=27, hmm=0.05, warp_w=0.9, weft_w=0.9, slub=0.10, thick=0.06, crimp=0.45, fiber=0.10, ak=0.10),
    "chiffon":       dict(color="#D8C5E2", repeat=20, rough=0.58, kind="chiffon", warp=42, weft=38, hmm=0.035, ak=0.08),
    "cotton_modal":  dict(color="#EDE3D3", repeat=25, rough=0.70, kind="knit", wales=18, courses=24, hmm=0.08, fuzz=0.12, ak=0.10),
    "denim":         dict(color="#2C4673", repeat=50, rough=0.82, kind="weave", weave="twill31", warp=26, weft=18, hmm=0.16, warp_w=1.02, weft_w=1.0, weft_r=0.65, slub=0.22, thick=0.10, crimp=0.42, fiber=0.18, ak=0.20, tone=0.08),
    "denim_stretch": dict(color="#4C6C9A", repeat=50, rough=0.78, kind="weave", weave="twill31", warp=30, weft=22, hmm=0.13, warp_w=1.02, weft_w=0.98, weft_r=0.7, slub=0.18, thick=0.08, crimp=0.4, fiber=0.15, ak=0.18, tone=0.06),
    "elastic":       dict(color="#1F1F24", repeat=25, rough=0.72, kind="elastic", ridge_mm=1.4, hmm=0.20, ak=0.14),
    "faux_leather":  dict(color="#3D2A23", repeat=50, rough=0.42, kind="leather", hmm=0.06, ak=0.10),
    "fleece":        dict(color="#A6A8AC", repeat=50, rough=0.93, kind="knit", wales=11, courses=15, hmm=0.20, fuzz=0.45, heather=0.10, ak=0.14),
    "foam":          dict(color="#D9B9A1", repeat=25, rough=0.66, kind="knit", wales=30, courses=40, hmm=0.03, fuzz=0.05, soft=0.6, ak=0.05),
    "french_terry":  dict(color="#9AAE93", repeat=50, rough=0.85, kind="knit", wales=13, courses=17, hmm=0.14, fuzz=0.22, heather=0.04, ak=0.14),
    "jersey_ce":     dict(color="#EEEBE5", repeat=25, rough=0.72, kind="knit", wales=15, courses=20, hmm=0.10, fuzz=0.15, ak=0.10),
    "jersey_cotton": dict(color="#C99F47", repeat=25, rough=0.80, kind="knit", wales=14, courses=18, hmm=0.11, fuzz=0.20, ak=0.14),
    "jersey_viscose":dict(color="#2E6A59", repeat=25, rough=0.55, kind="knit", wales=16, courses=21, hmm=0.08, fuzz=0.06, ak=0.12, hblur=1.1),
    "lace":          dict(color="#16151A", repeat=100, rough=0.60, kind="lace", hmm=0.20, ak=0.12),
    "linen":         dict(color="#CDBEA3", repeat=50, rough=0.86, kind="weave", weave="plain", warp=16, weft=15, hmm=0.13, warp_w=0.92, weft_w=0.92, slub=0.35, thick=0.08, crimp=0.5, fiber=0.22, ak=0.16, tone=0.05),
    "microfiber":    dict(color="#E1C8AE", repeat=20, rough=0.45, kind="tricot", wales=30, courses=40, hmm=0.04, ak=0.06, hblur=1.1),
    "poplin":        dict(color="#BDD2E6", repeat=25, rough=0.66, kind="weave", weave="plain", warp=50, weft=26, hmm=0.05, warp_w=0.96, weft_w=0.95, weft_r=1.25, slub=0.06, thick=0.05, crimp=0.4, fiber=0.08, ak=0.10),
    "power_mesh":    dict(color="#C99F88", repeat=25, rough=0.55, kind="mesh", pitch_mm=1.25, hole=0.62, hmm=0.10, ak=0.08),
    "rib":           dict(color="#B4644A", repeat=50, rough=0.78, kind="knit", wales=15, courses=19, rib=[0, 1], hmm=0.18, fuzz=0.15, ak=0.18),
    "satin":         dict(color="#6D1F34", repeat=20, rough=0.24, kind="weave", weave="satin5", warp=100, weft=40, hmm=0.022, warp_w=1.12, weft_w=1.05, slub=0.02, thick=0.02, crimp=0.2, fiber=0.03, ak=0.05, hblur=2.0),
    "sport":         dict(color="#E06C5A", repeat=25, rough=0.50, kind="knit", wales=22, courses=28, hmm=0.06, fuzz=0.04, interlock=True, ak=0.10, hblur=1.1),
    "suiting":       dict(color="#4A4E57", repeat=25, rough=0.74, kind="weave", weave="twill22", warp=40, weft=34, hmm=0.06, warp_w=0.95, weft_w=0.93, slub=0.06, thick=0.06, crimp=0.45, fiber=0.12, ak=0.10, heather=0.05),
    "sweater_knit":  dict(color="#B8936E", repeat=100, rough=0.92, kind="knit", wales=3.0, courses=4.0, hmm=0.70, fuzz=0.35, heather=0.06, ak=0.20, plies=True),
    "swim":          dict(color="#1E8A99", repeat=20, rough=0.36, kind="tricot", wales=28, courses=36, hmm=0.04, ak=0.06, hblur=1.1),
    "swim_lining":   dict(color="#E3D5C4", repeat=20, rough=0.62, kind="tricot", wales=30, courses=40, hmm=0.03, ak=0.05, hblur=1.1),
}

NAMES_RU = {}  # заполняется из fabrics.json при наличии

N = 2048
X = Y = None


def setup(size):
    global N, X, Y
    N = size
    Y, X = np.mgrid[0:N, 0:N].astype(np.float32)


# ---------------------------------------------------------------- шумы
def fnoise(rng, sx, sy=None):
    """Периодический гауссов шум, std 1. sx, sy — радиусы сглаживания в пикселях."""
    sy = sx if sy is None else sy
    w = rng.standard_normal((N, N)).astype(np.float32)
    F = np.fft.rfft2(w)
    fy = np.fft.fftfreq(N)[:, None]
    fx = np.fft.rfftfreq(N)[None, :]
    G = np.exp(-2.0 * np.pi ** 2 * ((fx * sx) ** 2 + (fy * sy) ** 2))
    n = np.fft.irfft2(F * G, s=(N, N)).astype(np.float32)
    n -= n.mean()
    return n / (n.std() + 1e-8)


def fbm(rng, s, octaves=4, gain=0.55, aspect=1.0):
    out = np.zeros((N, N), np.float32)
    a, tot = 1.0, 0.0
    for _ in range(octaves):
        out += a * fnoise(rng, s, s * aspect)
        tot += a
        a *= gain
        s *= 0.5
    return out / tot


def blur(a, s):
    if s <= 0:
        return a
    F = np.fft.rfft2(a)
    fy = np.fft.fftfreq(N)[:, None]
    fx = np.fft.rfftfreq(N)[None, :]
    return np.fft.irfft2(F * np.exp(-2.0 * np.pi ** 2 * s * s * (fx ** 2 + fy ** 2)), s=(N, N)).astype(np.float32)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def count(repeat_mm, per_cm, multiple=1):
    n = max(1, round(repeat_mm * per_cm / 10.0))
    return int(math.ceil(n / multiple) * multiple)


# ---------------------------------------------------------------- переплетения
def weave_matrix(name):
    if name == "plain":
        return np.array([[1, 0], [0, 1]])
    if name.startswith("twill"):
        over, under = int(name[5]), int(name[6])
        p = over + under
        # i — нить основы, j — уток. Сдвиг на 1 → диагональ.
        return np.array([[1 if (j - i) % p < over else 0 for j in range(p)] for i in range(p)])
    if name == "satin5":
        M = np.ones((5, 5), int)
        for i in range(5):
            M[i, (2 * i) % 5] = 0
        return M
    raise ValueError(name)


def weave(rng, m):
    """Тканое полотно. Основа вертикально (вдоль +V), уток горизонтально."""
    R = m["repeat"]
    M = weave_matrix(m["weave"])
    p, q = M.shape
    nwarp = count(R, m["warp"], p)
    nweft = count(R, m["weft"], q)
    u = X * nwarp / N
    v = Y * nweft / N
    iu = np.floor(u).astype(np.int64)
    jv = np.floor(v).astype(np.int64)
    fu = u - iu
    fv = v - jv
    s = np.where(M[iu % p, jv % q] == 1, 1.0, -1.0).astype(np.float32)
    # осевая линия основы вдоль V
    t = fv - 0.5
    jn = jv + np.where(t >= 0, 1, -1)
    snw = np.where(M[iu % p, jn % q] == 1, 1.0, -1.0)
    a = 0.5 * (1 - np.cos(np.pi * np.abs(t)))
    zw = s * (1 - a) + snw * a
    # осевая линия утка вдоль U
    tu = fu - 0.5
    inb = iu + np.where(tu >= 0, 1, -1)
    snf = np.where(M[inb % p, jv % q] == 1, 1.0, -1.0)
    au = 0.5 * (1 - np.cos(np.pi * np.abs(tu)))
    zf = -(s * (1 - au) + snf * au)

    pitch_w = N / nwarp
    pitch_f = N / nweft
    thick = m.get("thick", 0.08)
    tw = (1 + thick * rng.standard_normal(nwarp)).astype(np.float32)[iu % nwarp]
    tf = (1 + thick * rng.standard_normal(nweft)).astype(np.float32)[jv % nweft]
    slub = m.get("slub", 0.1)
    sw = 1 + slub * np.clip(fnoise(rng, pitch_w * 0.25, pitch_w * 5), -2.5, 2.5)
    sf = 1 + slub * np.clip(fnoise(rng, pitch_f * 5, pitch_f * 0.25), -2.5, 2.5)
    # утолщения сильнее меняют высоту нити, чем её ширину
    ww = np.clip(m.get("warp_w", 0.9) * tw * (1 + 0.3 * (sw - 1)), 0.3, 1.15)
    wf = np.clip(m.get("weft_w", 0.9) * tf * (1 + 0.3 * (sf - 1)), 0.3, 1.15)
    dw = np.abs(fu - 0.5) / (ww / 2)
    df = np.abs(fv - 0.5) / (wf / 2)
    crimp = m.get("crimp", 0.5)
    rw = m.get("warp_r", 1.0) * tw * sw
    rf = m.get("weft_r", 1.0) * tf * sf
    hw = crimp * zw + rw * np.sqrt(np.clip(1 - dw * dw, 0, 1))
    hf = crimp * zf + rf * np.sqrt(np.clip(1 - df * df, 0, 1))
    floor = -crimp - 0.6
    hw = np.where(dw < 1, hw, floor)
    hf = np.where(df < 1, hf, floor)
    top_w = hw >= hf
    h = np.maximum(hw, hf)
    cover = (dw < 1) | (df < 1)
    # волокна и крутка вдоль нити
    fib = m.get("fiber", 0.12)
    fw = fnoise(rng, 0.7, pitch_w * 1.2)
    ff = fnoise(rng, pitch_f * 1.2, 0.7)
    twist_w = np.sin(2 * np.pi * (fu * 1.0 + v * 2.2))
    twist_f = np.sin(2 * np.pi * (fv * 1.0 + u * 2.2))
    det = np.where(top_w, fw + 0.5 * twist_w, ff + 0.5 * twist_f)
    h = h + fib * det * cover
    # тон отдельных нитей — без смены цвета, только светлота
    tone = m.get("tone", 0.03)
    tone_w = (tone * rng.standard_normal(nwarp)).astype(np.float32)[iu % nwarp]
    tone_f = (tone * rng.standard_normal(nweft)).astype(np.float32)[jv % nweft]
    alb = np.where(top_w, tone_w, tone_f) + 0.04 * det
    return dict(h=h, cover=cover.astype(np.float32), alb=alb)


def chiffon(rng, m):
    mm = dict(m, weave="plain", warp_w=0.62, weft_w=0.6, slub=0.08, thick=0.08, crimp=0.4, fiber=0.25)
    r = weave(rng, mm)
    crepe = fbm(rng, 6, 3)
    r["h"] = r["h"] + 0.9 * crepe + 0.5 * fbm(rng, 40, 2)
    cov = blur(r["cover"], 0.8)
    r["opacity"] = 0.28 + 0.6 * cov
    return r


# ---------------------------------------------------------------- трикотаж
def ellipse_bump(px, py, cx, cy, ang, L, W):
    ca, sa = math.cos(ang), math.sin(ang)
    dx = px - cx
    dy = py - cy
    a = dx * ca + dy * sa
    b = -dx * sa + dy * ca
    q = (a / L) ** 2 + (b / W) ** 2
    return np.sqrt(np.clip(1 - q, 0, 1)), q < 1


def knit(rng, m):
    """Кулирная гладь (V-образные петли), ластик, интерлок."""
    R = m["repeat"]
    pattern = m.get("rib")
    mult = len(pattern) if pattern else 1
    nw = count(R, m["wales"], mult)
    nc = count(R, m["courses"])
    cw = N / nw
    ch = N / nc
    u = X / cw
    v = Y / ch
    iu = np.floor(u).astype(np.int64)
    jv = np.floor(v).astype(np.int64)
    thick = (1 + 0.07 * rng.standard_normal(nw)).astype(np.float32)
    barre = (1 + 0.03 * rng.standard_normal(nc)).astype(np.float32)
    h = np.full((N, N), -1.0, np.float32)
    leg = np.zeros((N, N), np.float32)
    ang = math.radians(m.get("angle", 24))
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            ci = iu + di
            cj = jv + dj
            px = X - ci * cw
            py = Y - cj * ch
            kind = np.zeros_like(px, dtype=np.int64) if not pattern else np.array(pattern)[ci % len(pattern)]
            t = thick[ci % nw] * barre[cj % nc]
            L = 0.64 * ch
            W = 0.25 * cw
            # левая нога: верх наружу (меньший y — выше)
            bl, il = ellipse_bump(px, py, 0.30 * cw, 0.52 * ch, math.pi / 2 - ang, L, W)
            br, ir = ellipse_bump(px, py, 0.70 * cw, 0.52 * ch, math.pi / 2 + ang, L, W)
            knit_h = np.maximum(bl, br) * t
            if pattern:
                # изнаночная петля: горизонтальный бугорок, утоплен
                bp, ip = ellipse_bump(px, py, 0.5 * cw, 0.5 * ch, 0.0, 0.62 * cw, 0.36 * ch)
                purl_h = bp * t * 0.8 - 0.9
                hh = np.where(kind == 1, np.where(ip, purl_h, -1.0), np.where(il | ir, knit_h, -1.0))
            else:
                hh = np.where(il | ir, knit_h, -1.0)
            upd = hh > h
            leg = np.where(upd, np.where(bl >= br, 1.0, -1.0), leg)
            h = np.maximum(h, hh)
    if m.get("interlock"):
        # интерлок: плотнее, столбики почти сливаются
        h = 0.6 * h + 0.4 * blur(h, cw * 0.35)
    fuzz = m.get("fuzz", 0.1)
    # волокна вдоль ноги петли
    fib = fnoise(rng, 0.8, 3.0)
    h = h + 0.25 * fib * (h > -0.9) + fuzz * fbm(rng, 2.0, 3)
    if m.get("plies"):
        # видимые пряди в толстой пряже
        s = np.sin(2 * np.pi * (u * 5 + v * 1.5 * leg))
        h = h + 0.10 * s * (h > -0.9)
    if m.get("soft"):
        h = (1 - m["soft"]) * h + m["soft"] * blur(h, cw * 0.4) + 0.3 * fbm(rng, 60, 2)
    alb = 0.04 * fib + m.get("heather", 0.0) * fnoise(rng, 1.2, 4.0)
    return dict(h=h, alb=alb)


def tricot(rng, m):
    """Основовязаное трико: мелкие наклонные петли, гладкая лицевая сторона."""
    r = knit(rng, dict(m, angle=12, fuzz=0.03))
    cw = N / count(m["repeat"], m["wales"])
    r["h"] = 0.75 * r["h"] + 0.25 * blur(r["h"], cw * 0.3)
    return r


def elastic(rng, m):
    R = m["repeat"]
    n = count(R, 10.0 / m["ridge_mm"])
    u = X * n / N
    fu = u - np.floor(u)
    ridge = np.sqrt(np.clip(1 - ((fu - 0.5) / 0.46) ** 2, 0, 1))
    k = knit(rng, dict(m, wales=n * 10.0 / R * 2, courses=n * 10.0 / R * 2.6, fuzz=0.05))
    h = 1.2 * ridge + 0.35 * k["h"]
    return dict(h=h, alb=k["alb"] * 0.5)


# ---------------------------------------------------------------- экокожа
def voronoi(rng, G):
    pts = rng.random((G, G, 2)).astype(np.float32)
    cell = N / G
    gx = X / cell
    gy = Y / cell
    ix = np.floor(gx).astype(np.int64)
    iy = np.floor(gy).astype(np.int64)
    F1 = np.full((N, N), 9.0, np.float32)
    F2 = np.full((N, N), 9.0, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx = ix + dx
            cy = iy + dy
            p = pts[cy % G, cx % G]
            d = np.hypot(gx - (cx + p[..., 0]), gy - (cy + p[..., 1]))
            F2 = np.where(d < F1, F1, np.minimum(F2, d))
            F1 = np.minimum(F1, d)
    return F1, F2


def leather(rng, m):
    R = m["repeat"]
    G1 = max(4, round(R / 1.6))
    G2 = max(4, round(R / 0.55))
    f1, f2 = voronoi(rng, G1)
    e = f2 - f1
    big = smoothstep(0.0, 0.32, e) * (1 - 0.35 * f1)
    g1, g2 = voronoi(rng, G2)
    small = smoothstep(0.0, 0.3, g2 - g1)
    h = 1.0 * big + 0.35 * small + 0.25 * fbm(rng, N / R * 8, 3)
    pores = fnoise(rng, 0.8)
    h = h - 0.12 * np.clip(pores - 1.6, 0, None)
    alb = -0.06 * (1 - big) + 0.02 * fnoise(rng, N / R * 3)
    rough = 0.10 * (1 - big)  # складки матовее
    return dict(h=h, alb=alb, rough=rough)


# ---------------------------------------------------------------- сетки
def hex_lattice(pitch_px):
    """Ближайший узел треугольной решётки с периодом тайла. Возвращает dx, dy, ax."""
    ncol = max(2, round(N / pitch_px))
    nrow = max(2, round(N / (pitch_px * math.sqrt(3) / 2)))
    nrow += nrow % 2
    ax = N / ncol
    ay = N / nrow
    best = np.full((N, N), 1e9, np.float32)
    bdx = np.zeros((N, N), np.float32)
    bdy = np.zeros((N, N), np.float32)
    r0 = np.round(Y / ay).astype(np.int64)
    for dr in (-1, 0, 1):
        r = r0 + dr
        off = (r % 2) * ax / 2
        c = np.round((X - off) / ax)
        cx = c * ax + off
        cy = r * ay
        dx = X - cx
        dy = (Y - cy) * (ax * math.sqrt(3) / 2) / ay
        d = dx * dx + dy * dy
        upd = d < best
        best = np.where(upd, d, best)
        bdx = np.where(upd, dx, bdx)
        bdy = np.where(upd, dy, bdy)
    return bdx, bdy, ax


def hexnorm(dx, dy):
    adx = np.abs(dx)
    return np.maximum(adx, (adx + math.sqrt(3) * np.abs(dy)) / 2)


def mesh(rng, m):
    R = m["repeat"]
    pitch = m["pitch_mm"] * N / R
    dx, dy, ax = hex_lattice(pitch)
    d = np.hypot(dx, dy * 1.15) / (ax / 2)
    hole = m["hole"]
    edge = smoothstep(hole - 0.08, hole + 0.12, d)
    k = knit(rng, dict(m, wales=10.0 / m["pitch_mm"] * 3, courses=10.0 / m["pitch_mm"] * 4, fuzz=0.04))
    h = 0.9 * edge + 0.25 * k["h"] * edge - 1.0 * (1 - edge)
    opacity = smoothstep(hole - 0.04, hole + 0.06, d)
    return dict(h=h, alb=k["alb"] * 0.5, opacity=opacity)


def lace(rng, m):
    """Эластичное кружево: тюль-сетка и рельефные розетки с обводным шнуром."""
    R = m["repeat"]
    ppm = N / R
    dx, dy, ax = hex_lattice(1.3 * ppm)
    hn = hexnorm(dx, dy) / (ax / 2)
    net = smoothstep(0.80, 0.90, hn)  # нити тюля по краям шестиугольников
    h = -1.0 + 0.9 * net
    op = net * 0.95
    motif = np.zeros((N, N), np.float32)
    cord = np.zeros((N, N), np.float32)
    holes = np.zeros((N, N), np.float32)

    def wrap(a):
        return (a + N / 2) % N - N / 2

    # крупные розетки в шахматном порядке 2 × 3 на тайл
    centers = []
    for r in range(3):
        for c in range(2):
            centers.append(((c + 0.5 * (r % 2) + 0.25) * N / 2, (r + 0.5) * N / 3, 1.0))
    # мелкие цветки между ними
    for r in range(3):
        for c in range(2):
            centers.append(((c + 0.5 * ((r + 1) % 2) + 0.25) * N / 2, (r + 1.0) * N / 3, 0.42))
    for k, (cx, cy, sc) in enumerate(centers):
        ddx = wrap(X - cx)
        ddy = wrap(Y - cy)
        rho = np.hypot(ddx, ddy) / ppm
        th = np.arctan2(ddy, ddx) + 0.4 * k
        Rm = 13.0 * sc
        petals = 6 if sc > 0.5 else 5
        rb = Rm * (0.74 + 0.26 * np.abs(np.cos(petals / 2 * th)) ** 0.7)
        inside = rho < rb
        motif = np.maximum(motif, inside.astype(np.float32))
        cord = np.maximum(cord, np.clip(1 - np.abs(rho - rb) / 0.55, 0, 1))
        # внутреннее кольцо со шнуром и центром
        ring = Rm * 0.42
        cord = np.maximum(cord, np.clip(1 - np.abs(rho - ring) / 0.45, 0, 1))
        cord = np.maximum(cord, np.clip(1 - rho / (Rm * 0.12), 0, 1) * 1.2)
        # прожилки лепестков
        vein = np.clip(1 - np.abs(np.sin(petals / 2 * th + np.pi / 2)) * rho / 0.35, 0, 1) * ((rho > ring) & inside)
        cord = np.maximum(cord, 0.7 * vein)
        # ажурные просветы между кольцом и центром
        eyes = (rho > Rm * 0.2) & (rho < Rm * 0.34)
        eyes &= np.abs(np.sin(petals / 2 * (th + 0.3))) > 0.55
        holes = np.maximum(holes, eyes.astype(np.float32))
    motif = blur(motif, 1.2)
    fill = fnoise(rng, 1.0) * 0.12 + 0.15 * np.sin(2 * np.pi * (X + Y) / (0.35 * ppm))  # плотный «полотняный» настил
    h = np.where(motif > 0.5, 0.15 + fill, h)
    op = np.maximum(op, smoothstep(0.35, 0.65, motif) * 0.98)
    h = np.maximum(h, 0.2 + 0.9 * cord)
    op = np.maximum(op, smoothstep(0.1, 0.4, cord))
    hb = blur(holes, 1.0)
    op = op * (1 - smoothstep(0.4, 0.7, hb) * (cord < 0.2))
    h = np.where((hb > 0.5) & (cord < 0.2), -1.0 + 0.9 * net, h)
    h = h + 0.10 * fnoise(rng, 0.9, 2.5)
    return dict(h=h, alb=0.03 * fnoise(rng, 1.0), opacity=np.clip(op, 0, 1))


GEN = dict(weave=weave, chiffon=chiffon, knit=knit, tricot=tricot, elastic=elastic,
           leather=leather, mesh=mesh, lace=lace)


# ---------------------------------------------------------------- карты
def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def hex_rgb(s):
    s = s.lstrip("#")
    return np.array([int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def build(fid, m, seed):
    rng = np.random.default_rng(seed)
    r = GEN[m["kind"]](rng, m)
    h = blur(r["h"].astype(np.float32), m.get("hblur", 0.6))
    lo, hi = np.percentile(h, [0.5, 99.5])
    hn = np.clip((h - lo) / (hi - lo + 1e-8), 0, 1)
    mmpp = m["repeat"] / N
    hmm = m["hmm"]
    hz = hn * hmm  # мм
    gx = (np.roll(hz, -1, 1) - np.roll(hz, 1, 1)) / (2 * mmpp)
    gy = (np.roll(hz, -1, 0) - np.roll(hz, 1, 0)) / (2 * mmpp)
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)  # DirectX: +Y вниз по изображению
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    base = srgb_to_lin(hex_rgb(m["color"]))
    mod = 1 + m.get("ak", 0.1) * (hn - hn.mean()) * 2 + r.get("alb", 0)
    if "cover" in r and "opacity" not in r:
        mod = mod * (1 - m.get("gapdark", 0.12) * (1 - blur(r["cover"], 0.7)))  # просветы плотной ткани темнее
    alb = np.clip(base[None, None, :] * mod[..., None], 0, 1)
    rough = m["rough"] + 0.10 * (0.5 - hn) + r.get("rough", 0) + 0.015 * fnoise(rng, 2.0)
    rough = np.clip(rough, 0.04, 1.0).astype(np.float32)
    out = dict(albedo=alb.astype(np.float32), normal=n.astype(np.float32), rough=rough,
               height=hn.astype(np.float32), height_mm=float(hmm))
    if "opacity" in r:
        out["opacity"] = np.clip(r["opacity"], 0, 1).astype(np.float32)
    return out


def save_maps(odir, fid, m, t, fabric_meta):
    os.makedirs(odir, exist_ok=True)
    p = os.path.join(odir, fid)
    Image.fromarray((lin_to_srgb(t["albedo"]) * 255 + 0.5).astype(np.uint8), "RGB").save(p + "_BaseColor.png")
    Image.fromarray(((t["normal"] * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8), "RGB").save(p + "_Normal_DX.png")
    Image.fromarray((t["rough"] * 255 + 0.5).astype(np.uint8), "L").save(p + "_Roughness.png")
    Image.fromarray((t["height"] * 65535 + 0.5).astype(np.uint16)).save(p + "_Height.png")
    files = ["BaseColor", "Normal_DX", "Roughness", "Height"]
    if "opacity" in t:
        Image.fromarray((t["opacity"] * 255 + 0.5).astype(np.uint8), "L").save(p + "_Opacity.png")
        files.append("Opacity")
    meta = {
        "schema": "uecloth-fabric-texture/1",
        "fabric": fid,
        "name": fabric_meta.get("name", fid),
        "construction": fabric_meta.get("construction", ""),
        "color_srgb": m["color"],
        "size_px": N,
        "repeat_mm": [m["repeat"], m["repeat"]],
        "texel_per_mm": N / m["repeat"],
        "grain": "основа / петельные столбики вдоль вертикали тайла (ось V)",
        "maps": {f: f"{fid}_{f}.png" for f in files},
        "color_space": {"BaseColor": "sRGB", "Normal_DX": "linear, DirectX (−Y)", "Roughness": "linear", "Height": "linear 16 bit", "Opacity": "linear"},
        "height_range_mm": [0.0, t["height_mm"]],
        "roughness_mean": round(float(t["rough"].mean()), 3),
        "ue_tiling_per_m": round(1000.0 / m["repeat"], 3),
    }
    with open(p.rsplit("/", 1)[0] + "/material.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--size", type=int, default=2048)
    ap.add_argument("--only", default="")
    ap.add_argument("--fabrics", default="", help="fabrics.json для имён тканей")
    a = ap.parse_args()
    setup(a.size)
    meta_src = {}
    if a.fabrics:
        meta_src = json.load(open(a.fabrics, encoding="utf-8"))["fabrics"]
    ids = [s for s in a.only.split(",") if s] or list(MATERIALS)
    summary = []
    for k, fid in enumerate(sorted(MATERIALS)):
        if fid not in ids:
            continue
        m = MATERIALS[fid]
        t = build(fid, m, seed=1000 + k)
        meta = save_maps(os.path.join(a.out, fid), fid, m, t, meta_src.get(fid, {}))
        np.savez_compressed(os.path.join(a.out, fid, ".cache.npz"), **{kk: (v.astype(np.float16) if isinstance(v, np.ndarray) else v) for kk, v in t.items()})
        summary.append(meta)
        print(fid, "ok", flush=True)
    with open(os.path.join(a.out, "materials.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
