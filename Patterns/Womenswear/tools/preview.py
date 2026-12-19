"""PNG previews without an SVG renderer: python3 preview.py OUT_DIR [IDS...]"""
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from geom import polygon, mid_point  # noqa: E402
from sizes import BODY, SIZES  # noqa: E402
from garments import CATALOG  # noqa: E402
from fabrics import F  # noqa: E402

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()

COL = dict(S=(37, 99, 235), M=(22, 163, 74), L=(220, 38, 38))


def render(g, scale=0.4, ss=2):
    scale = scale*ss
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
        pos[n] = (x-boxes[n][0][0]+20, y-boxes[n][0][1]+110)
        x += w+pad
        row = max(row, h+40)
    W = int((max(maxw, max(pos[n][0]+boxes[n][1][0] for n in names))+60)*scale)
    H = int((y+row+170)*scale)
    im = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(im)
    ft, fp, fe = font(int(15*ss)), font(int(10*ss)), font(int(8*ss))
    d.text((10*ss, 6*ss), f"{g['id']} · {g['name']} · {g['fit']}", fill=(0, 0, 0), font=ft)
    x0 = W-150*ss
    for i, s in enumerate(SIZES):
        d.line([(x0+i*45*ss, 16*ss), (x0+i*45*ss+18*ss, 16*ss)], fill=COL[s], width=2*ss)
        d.text((x0+i*45*ss+21*ss, 9*ss), s, fill=COL[s], font=fp)
    for n in names:
        ox, oy = pos[n]
        for s in SIZES:
            q = polygon(Gs[s].pieces[n].edges, 24)
            q = [((a+ox)*scale, (b+oy)*scale) for a, b in q]
            d.line(q+[q[0]], fill=COL[s], width=(2 if s == 'M' else 1)*ss)
        p = Gs['M'].pieces[n]
        c = (boxes[n][0]+boxes[n][1])/2
        a, b = c-p.grain*50, c+p.grain*50
        d.line([((a[0]+ox)*scale, (a[1]+oy)*scale), ((b[0]+ox)*scale, (b[1]+oy)*scale)], fill=(0, 0, 0), width=ss)
        lab = f"{n} · {F[p.fabric]['name']}"+(f' ×{p.layers}' if p.layers > 1 else '')
        d.text(((boxes[n][0][0]+ox)*scale, (boxes[n][0][1]+oy)*scale-14*ss), lab, fill=(0, 0, 0), font=fp)
        for e in p.edges:
            mid = mid_point(e)
            d.text(((mid[0]+ox)*scale, (mid[1]+oy)*scale), e.name, fill=(150, 150, 150), font=fe)
    return im.resize((W//ss, H//ss), Image.LANCZOS)


GROUPS = [('Бельё и домашняя одежда', 1, 15), ('Купальники', 16, 18), ('Верх', 19, 27), ('Платья', 28, 31),
          ('Юбки', 32, 35), ('Брюки и шорты', 36, 40), ('Мини- и микро-юбки', 41, 50),
          ('Топы с открытым животом', 51, 55)]


def sheets(out, images, cols=3, tw=620):
    for k, (title, a, b) in enumerate(GROUPS, 1):
        ims = [images[f'W{i:02d}'] for i in range(a, b+1)]
        th = [int(im.height*tw/im.width) for im in ims]
        rows = [ims[i:i+cols] for i in range(0, len(ims), cols)]
        rh = [max(th[i:i+cols]) for i in range(0, len(ims), cols)]
        sheet = Image.new('RGB', (cols*tw+(cols+1)*10, sum(rh)+10*(len(rows)+1)+40), 'white')
        ImageDraw.Draw(sheet).text((10, 8), title, fill=(0, 0, 0), font=font(22))
        y = 46
        for r, row in enumerate(rows):
            for c, im in enumerate(row):
                t = im.resize((tw, int(im.height*tw/im.width)), Image.LANCZOS)
                sheet.paste(t, (10+c*(tw+10), y))
            y += rh[r]+10
        sheet.save(os.path.join(out, f'sheet_{k}.png'), optimize=True)


if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    ids = sys.argv[2:]
    images = {}
    for g in CATALOG:
        if ids and g['id'] not in ids:
            continue
        images[g['id']] = render(g)
        images[g['id']].save(os.path.join(out, f"{g['id']}.png"), optimize=True)
    if not ids:
        sheets(out, images)
