"""Build the pattern set: JSON per garment, SVG per garment, fabric files, checks.

Usage: python3 build.py OUT_DIR
"""
import json
import math
import os
import sys
import hashlib
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from geom import polygon, self_intersections, signed_area, width_at, rnd  # noqa: E402
from sizes import BODY, SIZES, LABELS, SOURCE  # noqa: E402
from fabrics import F, chaos, preset, SOURCES  # noqa: E402
from garments import CATALOG, free_edges  # noqa: E402

COLORS = dict(S='#2563EB', M='#16A34A', L='#DC2626')
TOL_PLAIN = (3.0, 0.015)
TOL_EASE = 0.06
TOL_RATIO = 0.02


def piece_json(p):
    ops = []
    for i, e in enumerate(p.edges):
        o = e.ops()
        ops += o if i == 0 else o[1:]
    ops.append(['close'])
    fab = F[p.fabric]
    area = abs(signed_area(p.edges))
    return dict(
        fabric=p.fabric, layers=p.layers, grain=[round(float(p.grain[0]), 4), round(float(p.grain[1]), 4)],
        note=p.note, stiff_edges=p.stiff, area_mm2=round(area, 1),
        mass_g=round(area*1e-6*fab['weight_g_m2']*p.layers, 2),
        edges=[dict(name=e.name, length_mm=round(e.length(), 2), path=e.ops()) for e in p.edges],
        paths=dict(seam=ops))


def edge_dy(G, refs):
    dy = 0.0
    for r in refs:
        p, e = r.split('.', 1)
        ed = G.pieces[p].edge(e)
        dy += float(ed.end[1]-ed.start[1])
    return dy


def check_size(G, gid, size):
    issues = []
    for p in G.pieces.values():
        for a, b in zip(p.edges, p.edges[1:]+p.edges[:1]):
            if np.linalg.norm(a.end-b.start) > 1e-4:
                issues.append(f'{size} {p.name}: контур разорван между {a.name} и {b.name}')
        if signed_area(p.edges) <= 0:
            issues.append(f'{size} {p.name}: обратная ориентация')
        n = self_intersections(p.edges)
        if n:
            issues.append(f'{size} {p.name}: самопересечений контура {n}')
    used = {}
    seams = []
    for s in G.seams:
        for r in s['a']+s['b']:
            used[r] = used.get(r, 0)+1
            p, e = r.split('.', 1)
            try:
                G.pieces[p].edge(e)
            except KeyError:
                issues.append(f'{size} шов ссылается на неизвестное ребро {r}')
        la, lb = G.lengths(s['a']), G.lengths(s['b'])
        actual = lb/la
        t = s['type']
        ok = True
        if t == 'plain':
            ok = abs(la-lb) <= max(TOL_PLAIN[0], TOL_PLAIN[1]*max(la, lb))
        elif t == 'ease':
            ok = abs(la-lb)/max(la, lb) <= TOL_EASE
        else:
            ok = abs(actual-s.get('ratio', actual))/s.get('ratio', 1) <= TOL_RATIO
        if not ok:
            issues.append(f"{size} шов {'+'.join(s['a'])} ↔ {'+'.join(s['b'])}: {la:.1f} и {lb:.1f} мм ({t})")
        da, db = edge_dy(G, s['a']), edge_dy(G, s['b'])
        if abs(da) > 30 and abs(db) > 30 and np.sign(da) == np.sign(db):
            issues.append(f"{size} шов {'+'.join(s['a'])} ↔ {'+'.join(s['b'])}: рёбра идут в одну сторону")
        seams.append(dict(a=s['a'], b=s['b'], type=t, length_a_mm=round(la, 2), length_b_mm=round(lb, 2),
                          ratio_actual=round(actual, 4),
                          **{k: v for k, v in s.items() if k not in ('a', 'b', 'type')}))
    for r, c in used.items():
        if c > 1:
            issues.append(f'{size} ребро {r} входит в {c} шва')
    for r in free_edges(G):
        if r not in G.finish:
            issues.append(f'{size} свободное ребро {r} без обработки')
    for r in list(G.finish)+[c[k] for c in G.closures for k in ('a', 'b')]:
        p, e = r.split('.', 1)
        if p not in G.pieces or e not in [x.name for x in G.pieces[p].edges]:
            issues.append(f'{size} обработка или застёжка ссылается на неизвестное ребро {r}')
    girths = []
    for meas in G.measures:
        name, parts, body = meas[:3]
        tot = meas[3] if len(meas) > 3 else 0.0
        okm = True
        for pn, y in parts:
            w = width_at(G.pieces[pn].edges, y)
            if w is None:
                okm = False
                break
            tot += w[1]-w[0]
        if not okm:
            continue
        g = dict(name=name, finished_mm=round(tot, 1))
        if body:
            g['body_mm'] = body
            g['ease_pct'] = round(100*(tot/body-1), 1)
        girths.append(g)
    return issues, seams, girths


def svg(gid, title, sizes_G, fabric_names):
    L = sizes_G['L']
    names = list(L.pieces)
    boxes = {}
    for n in names:
        pts = np.vstack([polygon(sizes_G[s].pieces[n].edges, 16) for s in SIZES])
        boxes[n] = (pts.min(0), pts.max(0))
    # shelf packing
    maxw = 1400.0
    x = y = 0.0
    row_h = 0.0
    pos = {}
    pad = 60.0
    for n in sorted(names, key=lambda k: -(boxes[k][1][1]-boxes[k][0][1])):
        w, h = boxes[n][1]-boxes[n][0]
        if x > 0 and x+w > maxw:
            x = 0.0
            y += row_h+pad
            row_h = 0.0
        pos[n] = (x-boxes[n][0][0], y-boxes[n][0][1]+40)
        x += w+pad
        row_h = max(row_h, h+40)
    W = max(maxw, max(pos[n][0]+boxes[n][1][0] for n in names))+40
    H = y+row_h+120
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-20 -90 {W:.0f} {H:.0f}" '
           f'width="{W*0.6:.0f}" height="{H*0.6:.0f}" font-family="sans-serif">',
           '<rect x="-20" y="-90" width="100%" height="100%" fill="white"/>',
           f'<text x="0" y="-55" font-size="26" font-weight="bold">{gid} · {title}</text>',
           '<text x="0" y="-25" font-size="16" fill="#444">Чистые линии без припусков, мм. '
           'S синий, M зелёный, L красный. Стрелка — долевая нить. Детали показаны с лицевой стороны.</text>']
    for n in names:
        ox, oy = pos[n]
        out.append(f'<g transform="translate({ox:.1f},{oy:.1f})">')
        for s in SIZES:
            p = sizes_G[s].pieces[n]
            d = ''
            for i, e in enumerate(p.edges):
                for j, sg in enumerate(e.segs):
                    if i == 0 and j == 0:
                        d += f'M{sg.p[0][0]:.1f},{sg.p[0][1]:.1f}'
                    if len(sg.p) == 2:
                        d += f'L{sg.p[1][0]:.1f},{sg.p[1][1]:.1f}'
                    else:
                        d += 'C'+' '.join(f'{q[0]:.1f},{q[1]:.1f}' for q in sg.p[1:])
            d += 'Z'
            out.append(f'<path d="{d}" fill="none" stroke="{COLORS[s]}" stroke-width="{2.2 if s == "M" else 1.3}"/>')
        p = L.pieces[n]
        c = (boxes[n][0]+boxes[n][1])/2
        g = p.grain
        a, b = c-g*60, c+g*60
        out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="#111" '
                   'stroke-width="1.5" marker-end="url(#ar)" marker-start="url(#ar2)"/>')
        lab = f'{n} · {fabric_names[p.fabric]}'+(f' · ×{p.layers}' if p.layers > 1 else '')
        out.append(f'<text x="{boxes[n][0][0]:.1f}" y="{boxes[n][0][1]-12:.1f}" font-size="15">{lab}</text>')
        for e in p.edges:
            q = e.sample(16)
            mid = q[len(q)//2]
            out.append(f'<text x="{mid[0]:.1f}" y="{mid[1]:.1f}" font-size="10" fill="#777">{e.name}</text>')
        out.append('</g>')
    out.insert(1, '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
               'orient="auto"><path d="M0,0L10,5L0,10z"/></marker><marker id="ar2" viewBox="0 0 10 10" refX="1" '
               'refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M10,0L0,5L10,10z"/></marker></defs>')
    out.append('</svg>')
    return '\n'.join(out)+'\n'


def main(out):
    os.makedirs(os.path.join(out, 'garments'), exist_ok=True)
    os.makedirs(os.path.join(out, 'svg'), exist_ok=True)
    os.makedirs(os.path.join(out, 'presets'), exist_ok=True)
    fabric_names = {k: v['name'] for k, v in F.items()}
    all_issues = {}
    catalog = []
    used_fabrics = set()
    for g in CATALOG:
        Gs = {s: g['fn'](BODY[s]) for s in SIZES}
        sizes = {}
        issues = []
        for s in SIZES:
            G = Gs[s]
            iss, seams, girths = check_size(G, g['id'], s)
            issues += iss
            pieces = {n: piece_json(p) for n, p in G.pieces.items()}
            used_fabrics.update(p.fabric for p in G.pieces.values())
            sizes[s] = dict(body=BODY[s], pieces=pieces, seams=seams, finishes=G.finish,
                            closures=G.closures, girths=girths,
                            mass_g=round(sum(p['mass_g'] for p in pieces.values()), 1))
        # grading: area S < M < L for every piece
        for n in Gs['M'].pieces:
            a = [abs(signed_area(Gs[s].pieces[n].edges)) for s in SIZES]
            if not (a[0] <= a[1]+1e-6 and a[1] <= a[2]+1e-6):
                issues.append(f'{n}: площадь не растёт с размером {[round(x) for x in a]}')
        notes = list(dict.fromkeys(Gs['M'].notes))
        fabrics_used = sorted({p.fabric for G in Gs.values() for p in G.pieces.values()})
        doc = dict(schema='uecloth-pattern/1', id=g['id'], name=g['name'], category=g['category'],
                   fit=g['fit'], description=g['description'], main_fabric=g['main_fabric'],
                   fabrics=fabrics_used, unit='mm',
                   frame='y вниз; лиф: y=0 на линии плеч у основания шеи, x=0 по середине; '
                         'брюки и юбки: y=0 на линии талии. Детали показаны с лицевой стороны, '
                         'все контуры по часовой стрелке на экране.',
                   sizes=sizes, notes=notes)
        fn = f"{g['id']}.json"
        with open(os.path.join(out, 'garments', fn), 'w', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write('\n')
        with open(os.path.join(out, 'svg', f"{g['id']}.svg"), 'w', encoding='utf-8') as f:
            f.write(svg(g['id'], g['name'], Gs, fabric_names))
        all_issues[g['id']] = issues
        gm = sizes['M']['girths']
        catalog.append(dict(id=g['id'], name=g['name'], category=g['category'], fit=g['fit'],
                            main_fabric=g['main_fabric'], fabrics=fabrics_used,
                            pieces=len(Gs['M'].pieces), seams=len(Gs['M'].seams),
                            mass_g={s: sizes[s]['mass_g'] for s in SIZES},
                            ease_M={x['name']: x.get('ease_pct') for x in gm if 'ease_pct' in x},
                            file=f"garments/{fn}", svg=f"svg/{g['id']}.svg", description=g['description']))
    fabrics = {}
    for k in sorted(used_fabrics):
        f = dict(F[k])
        f['bending_B'] = list(f['bending_B'])
        f['shear_G'] = list(f['shear_G'])
        f['drape_pct'] = list(f['drape_pct'])
        f['chaos'] = chaos(F[k])
        fabrics[k] = f
        with open(os.path.join(out, 'presets', f'{k}.txt'), 'w', encoding='utf-8') as fp:
            fp.write(preset(F[k]))
    with open(os.path.join(out, 'fabrics.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(schema='uecloth-fabrics/1', units=dict(
            weight_g_m2='г/м²', thickness_mm='мм', stretch_pct='% рабочего удлинения при лёгкой нагрузке',
            bending_B='KES-F B, гс·см²/см, диапазон', shear_G='KES-F G, гс/(см·град), диапазон',
            friction_skin='коэффициент трения по сухой коже', drape_pct='коэффициент драпируемости, %'),
            sources=SOURCES, fabrics=fabrics), f, ensure_ascii=False, indent=1)
        f.write('\n')
    with open(os.path.join(out, 'sizes.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(schema='uecloth-sizes/1', unit='mm', labels=LABELS, sources=SOURCE, sizes=BODY),
                  f, ensure_ascii=False, indent=1)
        f.write('\n')
    with open(os.path.join(out, 'catalog.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(schema='uecloth-catalog/1', garments=catalog), f, ensure_ascii=False, indent=1)
        f.write('\n')
    rows = ['# Каталог: 40 изделий', '',
            'Создаётся скриптом tools/build.py. Прибавки — по готовой выкройке размера M, '
            'отрицательные значения означают растяжение изделия на теле. Масса — по площади деталей и '
            'поверхностной плотности ткани, без ниток и фурнитуры.', '',
            '| Код | Изделие | Группа | Посадка | Основная ткань | Деталей | Прибавки M, % | Масса S / M / L, г |',
            '|---|---|---|---|---|---:|---|---|']
    for c in catalog:
        ease = ', '.join(f"{k} {v:+.0f}" for k, v in c['ease_M'].items()) or '—'
        mass = ' / '.join(f"{c['mass_g'][s]:.0f}" for s in SIZES)
        rows.append(f"| [{c['id']}]({c['file']}) | {c['name']} | {c['category']} | {c['fit']} | "
                    f"{F[c['main_fabric']]['name']} | {c['pieces']} | {ease} | {mass} |")
    with open(os.path.join(out, 'CATALOG.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(rows)+'\n')
    with open(os.path.join(out, 'checks.json'), 'w', encoding='utf-8') as f:
        json.dump(all_issues, f, ensure_ascii=False, indent=1)
        f.write('\n')
    n = sum(len(v) for v in all_issues.values())
    print('garments', len(catalog), 'issues', n)
    for k, v in all_issues.items():
        for i in v:
            print(k, i)


if __name__ == '__main__':
    main(sys.argv[1])
