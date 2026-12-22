"""Спортивный бюстгальтер и трусы на общей развёртке Anny S/B/T.

Координаты нейтральной Anny S в метрах. Разметка привязана к поверхности,
поэтому сохраняется на других профилях, на границах полос и на швах UV.
"""
import numpy as np


def smooth(lo, hi, value):
    t = np.clip((value-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)


def distances(x, y, z):
    """Знаковые расстояния до кромок в мм. Положительное значение внутри ткани."""
    x, y, z = np.abs(x)*1000, y*1000, z*1000
    front = smooth(-5, 95, z)
    # Две широкие бретели с плавным переходом через плечо.
    rise = smooth(296, 425, y)
    outer = 164 - 43*rise
    neckline = 362 - 31*front
    inner = 80*np.sqrt(smooth(0, 1, (y-neckline)/107))
    scoop = np.maximum(neckline-y, x-inner)
    under = y - (181 - 6*smooth(0, 125, x))
    bra = np.minimum(np.minimum(under, outer-x), np.minimum(scoop, 502-y))
    # Выше на спине, глубже по центру. Вырезы ног закруглены к бокам.
    waist = 64 - 15*front + 8*smooth(40, 180, x) - y
    leg = -166 + (97 + 38*front)*smooth(18, 191, x)
    briefs = np.minimum(waist, y-leg)
    return bra, briefs, under, waist


def paint(pos, torso, base, normal_dx, rough, resolution):
    """Последний слой трёх карт. Внутри ткани все каналы независимы от кожи."""
    x, y, z = pos.transpose(2, 0, 1)
    region = torso & (np.abs(x) < .24) & (y > -.18) & (y < .51)
    if not region.any():
        return
    x, y, z = x[region], y[region], z[region]
    bra, briefs, under, waist = distances(x, y, z)
    dist = np.maximum(bra, briefs)
    aa = .40 * 4096 / resolution
    alpha = smooth(-aa, aa, dist)
    # Графитовый трикотаж, плотная резинка и две тонкие светлые строчки.
    edge = np.where(bra > briefs, under, waist)
    band = 1-smooth(17-aa, 17+aa, edge)
    trim = 1-smooth(3-aa, 3+aa, dist)
    stitch = 1-smooth(.45-aa, .45+aa, np.minimum(abs(edge-4), abs(edge-13)))
    phase = (x+.42*z)*4400
    rib = np.sin(phase)
    fabric = np.array([.043, .040, .045], dtype='f') * (
        1 + .065*rib - .36*band - .17*trim + 3.6*stitch)[:, None]
    detail = np.stack([.028*np.cos(phase), .018*np.sin(4200*y), np.ones_like(x)], axis=1)
    w = alpha[:, None]
    base[region] = base[region]*(1-w) + fabric*w
    normal = normal_dx[region]*(1-w) + detail*w
    normal_dx[region] = normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-8)
    rough[region] = rough[region]*(1-alpha) + (.78-.065*band+.02*rib)*alpha
