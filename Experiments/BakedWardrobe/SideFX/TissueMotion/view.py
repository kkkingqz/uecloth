"""Technical sectional replay of recorded 60 Hz tracks, no procedural skin animation."""
# ruff: noqa: B023  (drawing helpers are called within the current frame)

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from diagnose import events, rig
from PIL import Image, ImageDraw, ImageFont

INK = "#f4f7ff"
DIM = "#9baeca"
GRID = "#23354a"
MINT = "#46efd3"
GOLD = "#ffb963"
RED = "#ff7988"
BLUE = "#73aaff"
W, H = 1440, 864


@lru_cache(None)
def face(size, bold):
    suffix = "-Bold" if bold else ""
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + suffix + ".ttf", size)


def slice_edges(p, f, ax, level):
    a, b = np.roll(f, 1, axis=1), f
    mask = (p[a, ax] < level) != (p[b, ax] < level)
    l = p[a[mask]]
    h = p[b[mask]]
    u = (level - l[:, ax]) / (h[:, ax] - l[:, ax])
    return (l + (h - l) * u[:, None]).reshape(-1, 2, 3)


def draw_sequence(folder, first, case, stride=2):
    name, kind = case.split("_")
    path = Path(case)
    track = np.load(name + ".npz")
    skin = track["p"] * 1000.0
    mat = track["m"]
    heads = rig["bone_heads_cm"]
    labels = list(rig["labels"])
    piv = labels.index("spine02")
    j = np.einsum("tijk,ik->tij", mat, np.column_stack([heads, np.ones(len(heads))])) * 10
    tr = np.load(path / "trajectory.npz")
    ids = tr["ids"]
    x = tr["x"] * 1000.0
    metrics = np.load(path / "metrics.npz")
    zone = 2 if kind == "rail" else 0
    zname = "Живот" if zone == 2 else "Грудь слева"
    ctrl = None
    if (path / "tool.npz").exists():
        ex = np.load(path / "tool.npz")
        tool = x[:, len(tr["mass"]) :] if kind == "band" else ex["v"] * 1000.0
        comp = np.load("kneel_" + sys.argv[2] + "/trajectory.npz")
        np.testing.assert_array_equal(ids, comp["ids"])
        ctrl = comp["x"][:, : len(ids)] * 1000.0
    seq = events(name)
    titles = {
        "arms": "Подъём рук",
        "slow": "Приседание  ·  0,90 с вниз",
        "fast": "Приседание  ·  0,30 с вниз",
        "turn": "Разворот  ·  180° за 0,50 с",
        "kneel": "Переход на четвереньки",
        "band": "Упор в бандо",
        "rail": "Валик под животом",
        "shelf": "Площадка под грудью",
    }
    links = [["root", "spine04", "spine03", "spine02", "spine01", "neck01", "head"]]
    for side in (".L", ".R"):
        for lead, bones in [
            ("neck01", ["upperarm01", "lowerarm01", "wrist", "finger3-3"]),
            ("root", ["upperleg01", "lowerleg01", "foot", "toe1-2"]),
        ]:
            links.append([lead] + [s + side for s in bones])
    f = rig["faces"]
    tri = skin[0, f]
    f = f[(tri[:, :, 2].min(1) < 465) & (tri[:, :, 2].max(1) > -70) & (abs(tri[:, :, 0]).min(1) < 180)]
    index = first
    for i in range(0 if name == "series" else 108, len(skin), stride):
        key = next((k for k, v in seq.items() if i <= v[-1]), list(seq)[-1])
        lo, _stop, _held, _end, last = seq[key]
        title = titles.get(kind, titles[key])
        if key == "arms" and i < 120:
            title = "Усадка под весом"
        top = key == "turn"
        im = Image.new("RGB", (W, H), "#0c1522")
        d = ImageDraw.Draw(im)

        def label(x, y, s, size=22, color=INK, bold=False, anc="lm"):
            d.text((x, y), s, fill=color, font=face(size, bold), anchor=anc)

        label(45, 51, title, 36, bold=True)
        label(1394, 49, f"Anny S     /     {case}     /     {i / 60:.2f} с", 22, DIM, anc="rm")
        d.line((44, 95, 1395, 95), GRID, 2)
        label(46, 135, "Скелет", 24, bold=True)
        label(498, 135, "Поперечное сечение" if top else "Сечение вдоль корпуса", 24, bold=True)
        label(994, 135, zname, 24, bold=True)
        # Oblique orthographic view of the actual bone heads.
        q = j[i]
        a = 0.60 if name == "kneel" else 0.84
        u = q[:, 0] * np.sqrt(1 - a * a) + a * q[:, 1]
        v = q[:, 2] - 0.16 * q[:, 1]
        points = np.stack(
            [220 + (u - (u.max() + u.min()) * 0.5) * 0.34, 465 - (v - (v.max() + v.min()) * 0.5) * 0.34],
            axis=1,
        )
        for n, link in enumerate(links):
            pts = [tuple(points[labels.index(k)]) for k in link]
            clr = BLUE if n in (1, 2) else DIM
            d.line(pts, clr, 9, joint="curve")
            for pt in pts:
                d.circle(pt, 7, INK)
        d.circle(tuple(points[labels.index("head")]), 19, DIM)
        # Invert the current spine frame. No exaggeration of displacement.
        R = mat[i, piv, :, :3]
        trn = mat[i, piv, :, 3] * 10
        view = (
            (2, 271.0, [0, 1], [0, -48]) if top else (0, 60.0 if zone == 2 else 80.0, [1, 2], [-61, 157])
        )
        ax, plane, dims, center = view
        tile = Image.new("RGB", (450, 548), "#121f30")
        g = ImageDraw.Draw(tile)
        for xx in range(0, 450, 25):
            g.line((xx, 0, xx, 548), GRID)
        for yy in range(0, 548, 25):
            g.line((0, yy, 450, yy), GRID)

        def outline(verts, faces, col, size):
            local = (verts - trn) @ R
            seg = slice_edges(local, faces, ax, plane)[:, :, dims]
            disp = (seg - center) * [1.0, 1.0 if top else -1.0] + [225, 274]
            for pair in disp:
                g.line(tuple(pair.ravel()), fill=col, width=size)

        ref = skin[i].copy()
        if ctrl is not None:
            ref[ids] = ctrl[i]
            outline(tool[i], ex["f"], RED, 4)
        outline(ref, f, GOLD, 3)
        actual = skin[i].copy()
        actual[ids] = x[i, : len(ids)]
        outline(actual, f, MINT, 3)
        im.paste(tile, (486, 186))
        label(
            488, 766, "Сетка 25 мм    •    " + ("Z = 271 мм" if top else f"X = {plane:.0f} мм"), 18, DIM
        )
        # Signed correlation in anatomical axes, not the world position of the character.
        start = 0 if key == "arms" else lo
        traces = metrics["local"][:, zone].copy()
        if ctrl is not None:
            traces -= np.load("kneel_" + sys.argv[2] + "/metrics.npz")["local"][:, zone]
        else:
            traces -= traces[start]
        scale = max(5, 5 * np.ceil(abs(traces[start : last + 1]).max() / 5))
        label(
            994, 185, "Смещение относительно " + ("контроля" if ctrl is not None else "опоры"), 18, DIM
        )
        for k, (clr, lab) in enumerate([(BLUE, "влево"), (GOLD, "вперёд"), (MINT, "вверх")]):
            sign = -1 if k == 1 else 1
            yy = 234 + 42 * k
            label(994, yy, lab, 21, clr)
            label(1394, yy, f"{traces[i, k] * sign:+.1f} мм", 24, clr, True, "rm")
            u = np.arange(start, last + 1)
            pts = np.stack(
                [994 + 396 * (u - start) / (last - start), 548 - 130 * sign * traces[u, k] / scale],
                axis=1,
            )
            d.line(list(map(tuple, pts)), clr, 3)
        for b in [418, 548, 678]:
            d.line((994, b, 1390, b), DIM, 1)
        label(995, 389, f"±{scale:.0f} мм", 18, DIM)
        cursor = 994 + 396 * max(0, i - start) / (last - start)
        d.line((cursor, 409, cursor, 687), INK, 2)
        label(994, 722, "Оси связаны с корпусом", 18, DIM)
        label(45, 818, "SF7    /    Vellum Pressure", 19, DIM)
        label(488, 818, "●  " + ("Без упора" if ctrl is not None else "Скелетная поза"), 19, GOLD)
        label(716, 818, "●  Мягкие ткани", 19, MINT)
        if ctrl is not None:
            label(995, 818, "●  Ткань" if kind == "band" else "●  Препятствие", 19, RED)
        im.save(folder / f"{index:05d}.png", compress_level=2)
        index += 1
    return index


if __name__ == "__main__":
    folder = Path("views")
    folder.mkdir(exist_ok=True)
    n = 1
    for case in ["series_" + sys.argv[1], "kneel_" + sys.argv[2], *sys.argv[3:]]:
        n = draw_sequence(folder, n, case)
        print(case, n - 1, flush=True)
