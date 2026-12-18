"""PNG previews without an SVG renderer: python3 preview.py OUT_DIR [IDS...]"""
import os
import sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from geom import polygon  # noqa: E402
from sizes import BODY, SIZES  # noqa: E402
from garments import CATALOG  # noqa: E402

COL = dict(S=(37, 99, 235), M=(22, 163, 74), L=(220, 38, 38))


def render(g, scale=0.4):
    Gs = {s: g['fn'](BODY[s]) for s in SIZES}
    names = list(Gs['L'].pieces)
    boxes = {}
    for n in names:
        pts = np.vstack([polygon(Gs[s].pieces[n].edges, 16) for s in SIZES])
        boxes[n] = (pts.min(0), pts.max(0))
    maxw, pad = 1400.0, 60.0
    x = y = row = 0.0
    pos = {}
    for n in sorted(names, key=lambda k: -(boxes[k][1][1]-boxes[k][0][1])):
        w, h = boxes[n][1]-boxes[n][0]
        if x > 0 and x+w > maxw:
            x, y, row = 0.0, y+row+pad, 0.0
        pos[n] = (x-boxes[n][0][0]+20, y-boxes[n][0][1]+60)
        x += w+pad
        row = max(row, h+40)
    W = int((max(maxw, max(pos[n][0]+boxes[n][1][0] for n in names))+60)*scale)
    H = int((y+row+120)*scale)
    im = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(im)
    d.text((10, 5), f"{g['id']} {g['name']}", fill=(0, 0, 0))
    for n in names:
        ox, oy = pos[n]
        for s in SIZES:
            q = polygon(Gs[s].pieces[n].edges, 24)
            q = [((a+ox)*scale, (b+oy)*scale) for a, b in q]
            d.line(q+[q[0]], fill=COL[s], width=2 if s == 'M' else 1)
        p = Gs['M'].pieces[n]
        c = (boxes[n][0]+boxes[n][1])/2
        a, b = c-p.grain*50, c+p.grain*50
        d.line([((a[0]+ox)*scale, (a[1]+oy)*scale), ((b[0]+ox)*scale, (b[1]+oy)*scale)], fill=(0, 0, 0), width=1)
        d.text(((boxes[n][0][0]+ox)*scale, (boxes[n][0][1]+oy)*scale-12), n, fill=(0, 0, 0))
        for e in p.edges:
            qq = e.sample(8)
            mid = qq[len(qq)//2]
            d.text(((mid[0]+ox)*scale, (mid[1]+oy)*scale), e.name, fill=(150, 150, 150))
    return im


if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    ids = sys.argv[2:]
    for g in CATALOG:
        if ids and g['id'] not in ids:
            continue
        render(g).save(os.path.join(out, f"{g['id']}.png"))
