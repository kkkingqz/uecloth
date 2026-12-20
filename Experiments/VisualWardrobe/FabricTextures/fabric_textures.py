#!/usr/bin/env python3
"""Бесшовные PBR-текстуры тканей без принтов: один материал — один цвет.

Рельеф строится процедурно по конструкции ткани из fabrics.json
(полотняное, саржа, атлас, кулирная гладь, ластик, интерлок, трико,
сетка, кружево, экокожа). Нужны только NumPy и Pillow.

Запуск: python3 fabric_textures.py OUT_DIR [--size 4096] [--only id,id]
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
    "challis":       dict(color="#C98B86", repeat=25, rough=0.60, kind="weave", weave="plain", warp=30, weft=27, hmm=0.05, warp_w=0.9, weft_w=0.9, slub=0.10, thick=0.06, crimp=0.45, fiber=0.10, ak=0.10, hair=(60, 1.2, 0.05), sheen=0.5),
    "chiffon":       dict(color="#D8C5E2", repeat=20, rough=0.58, kind="chiffon", warp=42, weft=38, hmm=0.035, ak=0.08, hair=(20, 1.0, 0.03), sheen=0.4),
    "cotton_modal":  dict(color="#EDE3D3", repeat=25, rough=0.70, kind="knit", wales=18, courses=24, hmm=0.08, fuzz=0.12, ak=0.10, hair=(150, 1.2, 0.08), sheen=0.6),
    "denim":         dict(color="#2C4673", repeat=50, rough=0.82, kind="weave", weave="twill31", warp=26, weft=18, hmm=0.16, warp_w=1.02, weft_w=1.0, weft_r=0.7, slub=0.16, thick=0.04, crimp=0.6, wave=0.05, fiber=0.18, ak=0.20, tone=0.045, hair=(250, 1.8, 0.10), streak=0.04, sheen=0.5),
    "denim_stretch": dict(color="#4C6C9A", repeat=50, rough=0.78, kind="weave", weave="twill31", warp=30, weft=22, hmm=0.13, warp_w=1.02, weft_w=0.98, weft_r=0.72, slub=0.14, thick=0.04, crimp=0.55, wave=0.05, fiber=0.15, ak=0.18, tone=0.06, hair=(200, 1.6, 0.09), streak=0.03, sheen=0.5),
    "elastic":       dict(color="#1F1F24", repeat=25, rough=0.72, kind="elastic", ridge_mm=1.4, hmm=0.20, ak=0.14, hair=(40, 1.0, 0.04), sheen=0.5),
    "faux_leather":  dict(color="#3D2A23", repeat=50, rough=0.42, kind="leather", hmm=0.06, ak=0.10, sheen=0.0),
    "fleece":        dict(color="#A6A8AC", repeat=50, rough=0.93, kind="knit", wales=11, courses=15, hmm=0.20, fuzz=0.45, heather=0.10, ak=0.14, hair=(900, 2.5, 0.20), sheen=1.0),
    "foam":          dict(color="#D9B9A1", repeat=25, rough=0.66, kind="knit", wales=30, courses=40, hmm=0.03, fuzz=0.05, soft=0.6, ak=0.05, hair=(40, 0.8, 0.03), sheen=0.5),
    "french_terry":  dict(color="#9AAE93", repeat=50, rough=0.85, kind="knit", wales=13, courses=17, hmm=0.14, fuzz=0.22, heather=0.04, ak=0.14, hair=(400, 2.0, 0.14), sheen=0.8),
    "jersey_ce":     dict(color="#EEEBE5", repeat=25, rough=0.72, kind="knit", wales=15, courses=20, hmm=0.10, fuzz=0.15, ak=0.10, hair=(200, 1.4, 0.09), sheen=0.6),
    "jersey_cotton": dict(color="#C99F47", repeat=25, rough=0.80, kind="knit", wales=14, courses=18, hmm=0.11, fuzz=0.20, ak=0.14, hair=(300, 1.5, 0.11), sheen=0.7),
    "jersey_viscose":dict(color="#2E6A59", repeat=25, rough=0.55, kind="knit", wales=16, courses=21, hmm=0.08, fuzz=0.06, ak=0.12, hblur=1.1, hair=(60, 1.0, 0.04), sheen=0.45),
    "lace":          dict(color="#16151A", repeat=100, rough=0.60, kind="lace", hmm=0.20, ak=0.12, hair=(20, 0.8, 0.03), sheen=0.4),
    "linen":         dict(color="#CDBEA3", repeat=50, rough=0.86, kind="weave", weave="plain", warp=16, weft=15, hmm=0.13, warp_w=0.92, weft_w=0.92, slub=0.35, thick=0.08, crimp=0.5, fiber=0.22, ak=0.16, tone=0.05, hair=(250, 2.5, 0.12), streak=0.05, sheen=0.4),
    "microfiber":    dict(color="#E1C8AE", repeat=20, rough=0.45, kind="tricot", wales=30, courses=40, hmm=0.04, ak=0.06, hblur=1.1, sheen=0.35),
    "poplin":        dict(color="#BDD2E6", repeat=25, rough=0.66, kind="weave", weave="plain", warp=50, weft=26, hmm=0.05, warp_w=0.96, weft_w=0.95, weft_r=1.25, slub=0.06, thick=0.05, crimp=0.4, fiber=0.08, ak=0.10, hair=(120, 1.2, 0.06), sheen=0.4),
    "power_mesh":    dict(color="#C99F88", repeat=25, rough=0.55, kind="mesh", pitch_mm=1.25, hole=0.62, hmm=0.10, ak=0.08, sheen=0.4),
    "rib":           dict(color="#B4644A", repeat=50, rough=0.78, kind="knit", wales=15, courses=19, rib=[0, 1], hmm=0.18, fuzz=0.15, ak=0.18, hair=(280, 1.5, 0.10), sheen=0.7),
    "satin":         dict(color="#6D1F34", repeat=20, rough=0.24, kind="weave", weave="satin5", warp=100, weft=40, hmm=0.022, warp_w=1.12, weft_w=1.05, slub=0.02, thick=0.02, crimp=0.2, fiber=0.03, ak=0.05, hblur=2.0, sheen=0.2),
    "sport":         dict(color="#E06C5A", repeat=25, rough=0.50, kind="knit", wales=22, courses=28, hmm=0.06, fuzz=0.04, interlock=True, ak=0.10, hblur=1.1, hair=(30, 0.8, 0.03), sheen=0.4),
    "suiting":       dict(color="#4A4E57", repeat=25, rough=0.74, kind="weave", weave="twill22", warp=40, weft=34, hmm=0.06, warp_w=0.95, weft_w=0.93, slub=0.06, thick=0.06, crimp=0.45, fiber=0.12, ak=0.10, heather=0.05, hair=(200, 1.5, 0.08), sheen=0.6),
    "sweater_knit":  dict(color="#B8936E", repeat=100, rough=0.92, kind="knit", wales=3.0, courses=4.0, hmm=0.70, fuzz=0.35, heather=0.06, ak=0.20, plies=True, hair=(300, 6.0, 0.22), sheen=0.9),
    "swim":          dict(color="#1E8A99", repeat=20, rough=0.36, kind="tricot", wales=28, courses=36, hmm=0.04, ak=0.06, hblur=1.1, sheen=0.3),
    "swim_lining":   dict(color="#E3D5C4", repeat=20, rough=0.62, kind="tricot", wales=30, courses=40, hmm=0.03, ak=0.05, hblur=1.1, sheen=0.45),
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
    # нити не идеально прямые: медленные отклонения основы и утка
    wav = m.get("wave", 0.10)
    u = X * nwarp / N + wav * fnoise(rng, N / nwarp * 6, N / nweft * 25)
    v = Y * nweft / N + wav * fnoise(rng, N / nwarp * 25, N / nweft * 6)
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
    # пряжа: волокна лежат по спирали под углом крутки, местами рвутся
    fib = m.get("fiber", 0.12)
    tg = math.tan(math.radians(m.get("twist", 28)))
    nf = m.get("fibers", 6)
    fw = fnoise(rng, 0.7, pitch_w * 1.2)
    ff = fnoise(rng, pitch_f * 1.2, 0.7)
    hel_w = np.sin(2 * np.pi * (nf * fu + (Y / pitch_w) * nf * tg)) * (0.65 + 0.35 * fnoise(rng, pitch_w * 0.3, pitch_w * 2.5))
    hel_f = np.sin(2 * np.pi * (nf * fv + (X / pitch_f) * nf * tg)) * (0.65 + 0.35 * fnoise(rng, pitch_f * 2.5, pitch_f * 0.3))
    prof = np.where(top_w, np.sqrt(np.clip(1 - dw * dw, 0, 1)), np.sqrt(np.clip(1 - df * df, 0, 1)))
    det = np.where(top_w, 0.8 * hel_w + 0.5 * fw, 0.8 * hel_f + 0.5 * ff) * (0.4 + 0.6 * prof)
    h = h + fib * det * cover
    # тон отдельных нитей — без смены цвета, только светлота
    tone = m.get("tone", 0.03)
    tone_w = (tone * rng.standard_normal(nwarp)).astype(np.float32)[iu % nwarp]
    tone_f = (tone * rng.standard_normal(nweft)).astype(np.float32)[jv % nweft]
    streak = m.get("streak", 0.0) * fnoise(rng, pitch_w * 0.5, N / 3)  # неровный прокрас пряжи вдоль основы
    alb = np.where(top_w, tone_w + streak, tone_f) + 0.05 * det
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
def ellipse_bump(px, py, cx, cy, ang, L, W, twist=0.0, dip=0.0):
    ca, sa = math.cos(ang), math.sin(ang)
    dx = px - cx
    dy = py - cy
    a = dx * ca + dy * sa
    b = -dx * sa + dy * ca
    q = (a / L) ** 2 + (b / W) ** 2
    bump = np.sqrt(np.clip(1 - q, 0, 1))
    if dip:
        # концы ноги уходят под соседние петли, середина лежит сверху
        bump = bump * (1 - dip * smoothstep(0.3, 1.0, np.abs(a) / L))
    if twist:
        # две пряди, скрученные по спирали: ложбинка вдоль ноги петли
        bump = bump * (0.82 + 0.18 * np.sin(2 * np.pi * (b / W + twist * a / L)))
    return bump, q < 1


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
    # петли неровные: сдвиг, размер и наклон каждой петли свои
    jit = m.get("jitter", 0.07)
    jx = (jit * rng.standard_normal((nc, nw))).astype(np.float32)
    jy = (jit * rng.standard_normal((nc, nw))).astype(np.float32)
    js = (1 + 0.6 * jit * rng.standard_normal((nc, nw))).astype(np.float32)
    ply = m.get("ply", 2.2)
    h = np.full((N, N), -1.0, np.float32)
    soft = np.zeros((N, N), np.float32)  # мягкое объединение петель: без резких ступенек
    ksoft = m.get("ksoft", 7.0)
    leg = np.zeros((N, N), np.float32)
    ang = math.radians(m.get("angle", 24))
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            ci = iu + di
            cj = jv + dj
            px = X - ci * cw
            py = Y - cj * ch
            kind = np.zeros_like(px, dtype=np.int64) if not pattern else np.array(pattern)[ci % len(pattern)]
            sti = (cj % nc, ci % nw)
            t = thick[ci % nw] * barre[cj % nc] * js[sti]
            ox = jx[sti] * cw
            oy = jy[sti] * ch
            L = 0.86 * ch * js[sti]
            W = 0.23 * cw * js[sti]
            # левая нога: верх наружу (меньший y — выше)
            bl, il = ellipse_bump(px - ox, py - oy, 0.30 * cw, 0.52 * ch, math.pi / 2 - ang, L, W, ply, 0.6)
            br, ir = ellipse_bump(px - ox, py - oy, 0.70 * cw, 0.52 * ch, math.pi / 2 + ang, L, W, ply, 0.6)
            knit_h = np.maximum(bl, br) * t
            if pattern:
                # изнаночная петля: горизонтальный бугорок, утоплен
                bp, ip = ellipse_bump(px, py, 0.5 * cw, 0.5 * ch, 0.0, 0.62 * cw, 0.36 * ch)
                purl_h = bp * t * 0.8 - 0.9
                hh = np.where(kind == 1, np.where(ip, purl_h, -1.0), np.where(il | ir, knit_h - 0.35, -1.0))
            else:
                hh = np.where(il | ir, knit_h - 0.35, -1.0)
            upd = hh > h
            leg = np.where(upd, np.where(bl >= br, 1.0, -1.0), leg)
            h = np.maximum(h, hh)
            soft += np.exp(ksoft * (hh + 1.0))
    h = np.log(soft) / ksoft - 1.0 - math.log(9) / ksoft
    if m.get("interlock"):
        # интерлок: плотнее, столбики почти сливаются
        h = 0.6 * h + 0.4 * blur(h, cw * 0.35)
    fuzz = m.get("fuzz", 0.1)
    # волокна вдоль ноги петли
    fib = fnoise(rng, 0.8, 3.0)
    h = h + 0.25 * fib * (h > -0.9) + 0.4 * fuzz * fbm(rng, 2.5, 3)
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


# ---------------------------------------------------------------- ворс
def hair_layer(rng, repeat_mm, per_cm2, len_mm, curl=0.5):
    """Отдельные торчащие волокна: короткие изогнутые штрихи, бесшовно по тайлу."""
    from PIL import ImageDraw
    n = int(min(per_cm2 * (repeat_mm / 10.0) ** 2, 90000))
    ppm = N / repeat_mm
    img = Image.new("L", (3 * N, 3 * N), 0)
    dr = ImageDraw.Draw(img)
    seg = 6
    for _ in range(n):
        x, y = N + rng.random() * N, N + rng.random() * N
        a = rng.random() * 2 * np.pi
        L = len_mm * ppm * (0.4 + 0.9 * rng.random()) / seg
        pts = [(x, y)]
        for _k in range(seg):
            a += rng.normal(0, curl)
            x += L * math.cos(a)
            y += L * math.sin(a)
            pts.append((x, y))
        dr.line(pts, fill=int(110 + 145 * rng.random()), width=1)
    a = np.asarray(img, np.float32).reshape(3, N, 3, N).max(axis=(0, 2)) / 255.0
    return blur(a, 0.5)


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
    """Эластичное кружево в духе шантильи: тонкий тюль, цветы и листья
    плотной «полотняной» вязкой с ажурной серединой, обводка рельефным шнуром."""
    R = m["repeat"]
    ppm = N / R
    dx, dy, ax = hex_lattice(1.0 * ppm)
    hn = hexnorm(dx, dy) / (ax / 2)
    net = smoothstep(0.89, 0.95, hn)  # тонкие нити тюля по краям шестиугольников
    def wrap(a):
        return (a + N / 2) % N - N / 2

    dense = np.zeros((N, N), np.float32)   # плотная вязка
    half = np.zeros((N, N), np.float32)    # полуплотная (ажур)
    cord = np.zeros((N, N), np.float32)    # шнур обводки
    knots = np.zeros((N, N), np.float32)   # узелки в серединах

    def petal(ddx, ddy, ang, dist, A, B, kind="petal"):
        ca, sa = math.cos(ang), math.sin(ang)
        a = (ddx * ca + ddy * sa) / ppm - dist
        b = (-ddx * sa + ddy * ca) / ppm
        if kind == "leaf":
            wdt = B * np.sqrt(np.clip(1 - (a / A) ** 2, 0, 1)) + 1e-3
        else:  # лепесток: шире к краю, острый у центра
            wdt = B * np.sqrt(np.clip(1 - (a / A) ** 2, 0, 1)) * (0.45 + 0.55 * smoothstep(-A, 0.3 * A, a)) + 1e-3
        inside_a = np.abs(a) < A
        e = np.abs(b) / wdt
        ins = inside_a & (e < 1)
        edge = np.clip(1 - np.abs(e - 1) * wdt / 0.32, 0, 1) * (np.abs(a) < A * 1.02)
        return ins, edge, a, b, wdt

    # два цветка на тайл и стебель-волна между ними
    flowers = [(0.27 * N, 0.30 * N, 15.0, 0.0), (0.77 * N, 0.80 * N, 12.5, 0.6)]
    for cx, cy, Rm, rot in flowers:
        ddx = wrap(X - cx)
        ddy = wrap(Y - cy)
        k = 5
        for i in range(k):
            ang = rot + 2 * np.pi * i / k
            ins, edge, a, b, wdt = petal(ddx, ddy, ang, Rm * 0.55, Rm * 0.48, Rm * 0.58)
            # внешняя часть лепестка плотная, ближе к центру ажур
            inner = (a < -0.05 * Rm)
            dense = np.maximum(dense, (ins & ~inner).astype(np.float32))
            half = np.maximum(half, (ins & inner).astype(np.float32))
            cord = np.maximum(cord, edge)
            # прожилка лепестка
            vein = np.clip(1 - np.abs(b) / 0.16, 0, 1) * ins * (a > -0.3 * Rm)
            cord = np.maximum(cord, 0.55 * vein)
        rho = np.hypot(ddx, ddy) / ppm
        core = rho < Rm * 0.2
        dense = np.where(core, 0.0, dense)
        half = np.where(core, 0.0, half)
        # узелки в середине цветка
        th = np.arctan2(ddy, ddx)
        for rr, nn in ((Rm * 0.07, 1), (Rm * 0.14, 7)):
            for j in range(nn):
                kx = rr * math.cos(2 * np.pi * j / nn) if nn > 1 else 0
                ky = rr * math.sin(2 * np.pi * j / nn) if nn > 1 else 0
                d = np.hypot(ddx / ppm - kx, ddy / ppm - ky)
                knots = np.maximum(knots, np.sqrt(np.clip(1 - (d / 0.55) ** 2, 0, 1)))
        cord = np.maximum(cord, np.clip(1 - np.abs(rho - Rm * 0.2) / 0.3, 0, 1))
    # стебель: волна поперёк тайла (целое число периодов — бесшовно)
    for y0, ph in ((0.55 * N, 0.0), (0.05 * N, np.pi)):
        amp = 0.09 * N
        f = y0 + amp * np.sin(2 * np.pi * X / N + ph)
        fp = amp * 2 * np.pi / N * np.cos(2 * np.pi * X / N + ph)
        dist = np.abs(wrap(Y - f)) / np.sqrt(1 + fp * fp) / ppm
        cord = np.maximum(cord, np.clip(1 - dist / 0.45, 0, 1))
        # листья вдоль стебля, поочерёдно
        for i in range(6):
            xs = (i + 0.5) / 6 * N
            ys = y0 + amp * math.sin(2 * np.pi * xs / N + ph)
            slope = math.atan(amp * 2 * np.pi / N * math.cos(2 * np.pi * xs / N + ph))
            side = 1 if i % 2 else -1
            ang = slope + side * 0.9
            ddx = wrap(X - xs)
            ddy = wrap(Y - ys)
            ins, edge, a, b, wdt = petal(ddx, ddy, ang, 5.2, 4.6, 2.0, "leaf")
            dense = np.maximum(dense, ins.astype(np.float32))
            cord = np.maximum(cord, edge)
            cord = np.maximum(cord, 0.5 * np.clip(1 - np.abs(b) / 0.12, 0, 1) * ins)
    # пико: точки-горошины по тюлю
    pk = rng.random((40, 2)) * N
    for px_, py_ in pk:
        d = np.hypot(wrap(X - px_), wrap(Y - py_)) / ppm
        knots = np.maximum(knots, 0.8 * np.sqrt(np.clip(1 - (d / 0.45) ** 2, 0, 1)))
    dense = blur(dense, 0.8)
    half = blur(half, 0.8)
    # «полотняная» вязка: мелкая сетка перекрещенных нитей
    cs = ppm / 2.2
    weave_fill = 0.5 + 0.25 * (np.sin(2 * np.pi * (X + Y) / cs) + np.sin(2 * np.pi * (X - Y) / cs))
    half_fill = smoothstep(0.55, 0.8, 0.5 + 0.5 * np.sin(2 * np.pi * (X + Y) / (cs * 1.6))) * 0.6 + smoothstep(0.55, 0.8, 0.5 + 0.5 * np.sin(2 * np.pi * (X - Y) / (cs * 1.6))) * 0.6
    h = -1.0 + 0.8 * net
    op = 0.95 * net
    h = np.maximum(h, np.where(dense > 0.5, 0.05 + 0.25 * weave_fill, -9))
    op = np.maximum(op, smoothstep(0.3, 0.7, dense) * (0.82 + 0.15 * weave_fill))
    hh = np.clip(half_fill, 0, 1)
    h = np.maximum(h, np.where(half > 0.5, -0.4 + 0.5 * hh, -9))
    op = np.maximum(op, smoothstep(0.3, 0.7, half) * np.clip(0.15 + 0.85 * hh, 0, 1))
    # шнур скрученный: спиральные полосы вдоль
    cord_h = 0.35 + 0.75 * cord * (0.85 + 0.15 * np.sin(2 * np.pi * (X - Y) / (0.3 * ppm)))
    h = np.where(cord > 0.05, np.maximum(h, cord_h), h)
    op = np.maximum(op, smoothstep(0.05, 0.35, cord))
    h = np.maximum(h, 0.3 + 0.7 * knots * (knots > 0.05) - 9 * (knots <= 0.05))
    op = np.maximum(op, smoothstep(0.05, 0.3, knots))
    h = h + 0.08 * fnoise(rng, 0.9, 2.5)
    return dict(h=h, alb=0.03 * fnoise(rng, 1.0) + 0.05 * cord, opacity=np.clip(op, 0, 1))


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
    h = blur(r["h"].astype(np.float32), m.get("hblur", 0.6) * N / 2048)  # сглаживание в мм не зависит от размера
    hair = None
    if m.get("hair"):
        dens, ln, amp = m["hair"]
        hair = hair_layer(rng, m["repeat"], dens, ln)
        span = float(np.percentile(h, 99.5) - np.percentile(h, 0.5))
        h = h + amp * span * hair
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
    if hair is not None:
        mod = mod + 0.10 * hair  # волокна на свету чуть светлее
    alb = np.clip(base[None, None, :] * mod[..., None], 0, 1)
    rough = m["rough"] + 0.10 * (0.5 - hn) + r.get("rough", 0) + 0.015 * fnoise(rng, 2.0)
    if hair is not None:
        rough = rough + 0.08 * hair
    rough = np.clip(rough, 0.04, 1.0).astype(np.float32)
    # затенение впадин: насколько точка ниже окрестности на нескольких масштабах (мм)
    occ = np.zeros_like(hz)
    for rad_mm, w in ((0.05, 0.5), (0.15, 0.35), (0.4, 0.15)):
        sg = max(rad_mm / mmpp, 0.7)
        occ += w * np.clip(blur(hz, sg) - hz, 0, None) / max(hmm, 1e-6)
    ao = np.clip(1 - m.get("ao", 2.2) * occ, 0.25, 1).astype(np.float32)
    # маска цвета: BaseColor без оттенка, BaseColor = цвет × маска (в линейном пространстве)
    mask = np.clip(mod, 0, MASK_SCALE).astype(np.float32)
    out = dict(albedo=alb.astype(np.float32), normal=n.astype(np.float32), rough=rough, ao=ao, mask=mask,
               height=hn.astype(np.float32), height_mm=float(hmm))
    if "opacity" in r:
        out["opacity"] = np.clip(r["opacity"], 0, 1).astype(np.float32)
    return out


MASK_SCALE = 2.0  # ColorMask хранит маску / 2, чтобы поместить светлые места выше 1


def save_mask(p, t):
    Image.fromarray((t["mask"] / MASK_SCALE * 255 + 0.5).astype(np.uint8), "L").save(p + "_ColorMask.png")


def fuzz_hex(m):
    """Цвет ворса для Cloth в UE: тот же оттенок, светлее."""
    c = hex_rgb(m["color"])
    f = np.clip(c + (1 - c) * 0.35, 0, 1)
    return "#" + "".join(f"{int(v * 255 + 0.5):02X}" for v in f)


def save_maps(odir, fid, m, t, fabric_meta):
    os.makedirs(odir, exist_ok=True)
    p = os.path.join(odir, fid)
    Image.fromarray((lin_to_srgb(t["albedo"]) * 255 + 0.5).astype(np.uint8), "RGB").save(p + "_BaseColor.png")
    Image.fromarray(((t["normal"] * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8), "RGB").save(p + "_Normal_DX.png")
    Image.fromarray((t["rough"] * 255 + 0.5).astype(np.uint8), "L").save(p + "_Roughness.png")
    Image.fromarray((t["height"] * 65535 + 0.5).astype(np.uint16)).save(p + "_Height.png")
    Image.fromarray((t["ao"] * 255 + 0.5).astype(np.uint8), "L").save(p + "_AO.png")
    save_mask(p, t)
    files = ["BaseColor", "Normal_DX", "Roughness", "Height", "AO", "ColorMask"]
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
        "color_space": {"BaseColor": "sRGB", "Normal_DX": "linear, DirectX (−Y)", "Roughness": "linear", "Height": "linear 16 bit", "AO": "linear", "ColorMask": "linear, значение × 2", "Opacity": "linear"},
        "color_mask_scale": MASK_SCALE,
        "color_linear": [round(float(v), 6) for v in srgb_to_lin(hex_rgb(m["color"]))],
        "height_range_mm": [0.0, t["height_mm"]],
        "roughness_mean": round(float(t["rough"].mean()), 3),
        "ue_tiling_per_m": round(1000.0 / m["repeat"], 3),
        "ue_cloth": {"shading_model": "Cloth", "fuzz_color_srgb": fuzz_hex(m), "cloth": m.get("sheen", 0.5)},
    }
    with open(p.rsplit("/", 1)[0] + "/material.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--size", type=int, default=4096)
    ap.add_argument("--only", default="")
    ap.add_argument("--fabrics", default="", help="fabrics.json для имён тканей")
    ap.add_argument("--mask-only", action="store_true", help="дописать ColorMask к уже посчитанным тайлам")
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
        if a.mask_only:
            # тот же seed даёт тот же тайл: пишем только маску и дополняем material.json
            save_mask(os.path.join(a.out, fid, fid), t)
            jp = os.path.join(a.out, fid, "material.json")
            meta = json.load(open(jp, encoding="utf-8"))
            meta["maps"]["ColorMask"] = f"{fid}_ColorMask.png"
            meta["color_space"]["ColorMask"] = "linear, значение × 2"
            meta["color_mask_scale"] = MASK_SCALE
            meta["color_linear"] = [round(float(v), 6) for v in srgb_to_lin(hex_rgb(m["color"]))]
            with open(jp, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=1)
        else:
            meta = save_maps(os.path.join(a.out, fid), fid, m, t, meta_src.get(fid, {}))
        summary.append(meta)
        print(fid, "ok", flush=True)
    # общий список по всем папкам тканей, а не только по посчитанным сейчас
    allm = []
    for fid in sorted(MATERIALS):
        jp = os.path.join(a.out, fid, "material.json")
        if os.path.exists(jp):
            allm.append(json.load(open(jp, encoding="utf-8")))
    with open(os.path.join(a.out, "materials.json"), "w", encoding="utf-8") as f:
        json.dump(allm, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
