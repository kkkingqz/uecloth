"""Parametric blocks: torso, sleeve, bands, trousers, skirts, briefs, bra, hood.

Every builder works in mm with y down. A bodice has y = 0 at the shoulder
line through the base of the neck, x = 0 on the centre line. Trousers and
skirts have y = 0 at the waist line.
"""
import math
import numpy as np
from geom import (P, Seg, Edge, Pen, mirror_full, mirror_piece_edges, orient, solve,
                  bez_len, width_at, area)


class Piece:
    def __init__(self, name, edges, fabric='main', grain=(0, 1), layers=1, note='', stiff=()):
        self.name = name
        self.edges = orient(list(edges))
        self.fabric = fabric
        g = np.asarray(grain, float)
        self.grain = g/np.linalg.norm(g)
        self.layers = layers
        self.note = note
        self.stiff = list(stiff)
        names = [e.name for e in self.edges]
        assert len(names) == len(set(names)), (name, names)

    def edge(self, n):
        for e in self.edges:
            if e.name == n:
                return e
        raise KeyError(f'{self.name}.{n}')

    def mirrored(self, name):
        return Piece(name, mirror_piece_edges(self.edges), self.fabric,
                     (-self.grain[0], self.grain[1]), self.layers, self.note, self.stiff)


class Garment:
    def __init__(self):
        self.pieces = {}
        self.seams = []
        self.finish = {}
        self.closures = []
        self.measures = []   # (name, [(piece, y)], body_mm)
        self.notes = []

    def add(self, *pieces):
        for p in pieces:
            assert p.name not in self.pieces, p.name
            self.pieces[p.name] = p

    def seam(self, a, b, kind='plain', **kw):
        a = [a] if isinstance(a, str) else list(a)
        b = [b] if isinstance(b, str) else list(b)
        self.seams.append(dict(a=a, b=b, type=kind, **kw))

    def fin(self, refs, kind, **kw):
        for r in ([refs] if isinstance(refs, str) else refs):
            self.finish[r] = dict(type=kind, **kw)

    def length(self, ref):
        p, e = ref.split('.', 1)
        return self.pieces[p].edge(e).length()

    def lengths(self, refs):
        return sum(self.length(r) for r in refs)


# ---------------------------------------------------------------- torso

NECKS = {
    # front depth, back depth (None: default from neck width)
    'crew': (None, 18), 'high': (None, 15), 'scoop': (125, 30), 'deep_scoop': (165, 40),
    'v': (190, 20), 'boat': (30, 15), 'deep_v': (240, 25), 'square': (120, 25),
}


def torso(G, m, *, length, eb, ew, eh, flare=0.0, neck='crew', nd=None, bnd=None,
          widen=0.0, arm='set', drop=0.0, sh_in=0.0, ad_add=0.0, back_arm=None,
          strap=None, front_open=0.0, cb=False, princess=False, split_neck=False,
          fabric='main', grain=(0, 1), back_length=None, front_note='', back_note='', bottom=None, straight=False):
    """Front and back of a bodice or a dress. Adds pieces, shoulder, side,
    princess and centre back seams to G. Returns the references needed by
    the garment (armholes, neck, hem) in sewing order."""
    grade = 1.5*(m['back_waist']-400)
    length = length+grade
    if back_length is not None:
        back_length = back_length+grade
    nw = m['neck']/6+5+widen
    if neck == 'high':
        nw -= 3
    fd, bd = NECKS[neck]
    nd_f = nd if nd is not None else (fd if fd is not None else nw+(5 if neck == 'high' else 15))
    nd_b = bnd if bnd is not None else bd
    span = m['shoulder_span']/2
    sx = span+drop-sh_in
    sy = m['shoulder_slope']*(sx-nw)/(span-nw)
    ad = 0.215*m['bust']+10+ad_add
    hb0 = m['bust']*(1+eb)/4
    wy = m['back_waist']
    hy = wy+m['waist_to_hip']
    hw = m['waist']*(1+ew)/4
    hh = m['hips']*(1+eh)/4
    if straight:
        hw = max(hw, hb0-4)
        hh = max(hh, hw+4)
    out = dict(ad=ad, wy=wy, hy=hy, nw=nw, sx=sx, sy=sy)

    def half(side):
        hb = hb0+(8 if side == 'front' else -8)*(1 if princess else 0)
        L = length if (side == 'front' or back_length is None) else back_length
        # side seam with optional princess suppression
        if princess:
            dw = max(0.0, 0.5*(hb-hw))
            dh = 0.25*dw
        else:
            dw = dh = 0.0
        top_side = ad
        if strap:
            top_side = ad+strap.get('side_drop', 30)
        lv = [(top_side, hb)]
        if L > wy+30:
            lv.append((wy, hw+dw))
        if L > hy+30:
            lv.append((hy, hh+dh))
        if L <= wy:
            hem_x = hb+(hw+dw-hb)*(L-ad)/(wy-ad)
        elif L <= hy:
            hem_x = hw+dw+(hh+dh-hw-dw)*(L-wy)/(hy-wy)
        else:
            hem_x = hh+dh
        hem_x += flare
        prev = lv[-1]
        ang = math.atan2(hem_x-prev[1], L-prev[0])
        rise = float(np.clip(0.5*hem_x*math.tan(ang), -8, 60))
        side_pts = [(x, y) for y, x in lv[1:]]+[(hem_x, L-rise)]
        neck_d = nd_f if side == 'front' else nd_b
        # armhole
        armhole = None
        style = arm if side == 'front' else (back_arm or arm)
        if not strap:
            s_x, s_y = sx, sy
            if style == 'racer':
                s_x = nw+22
                s_y = m['shoulder_slope']*(s_x-nw)/(span-nw)
                c1 = P(s_x+5, s_y+0.75*(ad-s_y))
                c2 = P(hb-0.55*(hb-s_x), ad)
            elif style == 'tank':
                s_x = nw+(22 if back_arm == 'racer' else 45)
                s_y = m['shoulder_slope']*(s_x-nw)/(span-nw)
                c1 = P(s_x-2, s_y+0.6*(ad-s_y))
                c2 = P(hb-0.5*(hb-s_x), ad)
            else:
                inset = 4 if drop > 20 else (14 if side == 'front' else 8)
                c1 = P(s_x-inset, s_y+0.5*(ad-s_y))
                c2 = P(hb-0.45*(hb-s_x+inset), ad)
            armhole = Seg([P(s_x, s_y), c1, c2, P(hb, ad)])
        return dict(hb=hb, L=L, dw=dw, dh=dh, side_pts=side_pts, hem_x=hem_x, rise=rise,
                    neck_d=neck_d, armhole=armhole, side_dir=(hem_x-prev[1], L-prev[0]))

    def draw_top(pen, h, side):
        """neck, shoulder, armhole up to the underarm, or the strap top."""
        if strap:
            s = strap[side]
            w = strap.get('width', 12)
            pen.tangent((s['x']-w/2, s['y']), (1, -0.15), (1, -0.6), 'top_c', k=0.4)
            pen.line((s['x']+w/2, s['y']), 'strap')
            pen.tangent((h['hb'], ad+strap.get('side_drop', 30)), (0.6, 1), (1, 0.15), 'top', k=0.45)
            return
        nd_ = h['neck_d']
        a = h['armhole']
        if side == 'front' and neck in ('v', 'deep_v'):
            pen.line((nw, 0), 'neck')
        elif side == 'front':
            pen.curve((0.55*nw, nd_), (nw, 0.5*nd_), (nw, 0), 'neck')
        else:
            pen.curve((0.5*nw, nd_), (0.95*nw, 0.4*nd_), (nw, 0), 'neck')
        pen.line(a.p[0], 'shoulder')
        pen.curve(a.p[1], a.p[2], a.p[3], 'armhole')

    def draw_hem(pen, h, x_end=0.0):
        d = np.array(h['side_dir'], float)
        d /= np.linalg.norm(d)
        inward = (-d[1], d[0])
        pen.tangent((x_end, h['L']), inward, (-1, 0), 'hem', k=0.4)

    def plain_half(side):
        h = half(side)
        start_y = (strap[side]['cf'] if strap else h['neck_d'])
        pen = Pen((0, start_y))
        draw_top(pen, h, side)
        if bottom:
            y_side = hy-bottom['leg_cut']
            hwx = hw+(hh-hw)*min(1.0, (y_side-wy)/(hy-wy))
            pen.smooth([(hw, wy), (hwx, y_side)], 'side', t0=(0.05, 1))
            yc = wy+bottom['crotch']+(bottom.get('back_extra', 0) if side == 'back' else 0)
            gw = bottom.get('gw', 60)
            if side == 'front':
                pen.tangent((gw/2, yc), (-0.95, 0.45), (-0.15, 1), 'leg', k=0.5)
            else:
                pen.tangent((gw/2, yc), (-0.3, 1), (-0.7, 1), 'leg', k=0.6)
            pen.line((0, yc), 'crotch')
            return h, pen.edges()
        pen.smooth(h['side_pts'], 'side', t0=(0.05, 1))
        draw_hem(pen, h)
        return h, pen.edges()

    def princess_halves(side):
        h = half(side)
        a = h['armhole']
        a1, a2 = a.split(0.45)
        pa = a1.end
        xbp = m['bust_span']/2 if side == 'front' else 0.5*h['hb']
        dw, dh, L = h['dw'], h['dh'], h['L']
        ctr, sid = [(xbp, ad)], [(xbp, ad)]
        if L > wy+30:
            ctr.append((xbp-dw/2, wy)); sid.append((xbp+dw/2, wy))
        if L > hy+30:
            ctr.append((xbp-dh/2, hy)); sid.append((xbp+dh/2, hy))
        ctr.append((xbp, L)); sid.append((xbp, L))
        pen = Pen((0, h['neck_d']))
        nd_ = h['neck_d']
        if side == 'front' and neck in ('v', 'deep_v'):
            pen.line((nw, 0), 'neck')
        elif side == 'front':
            pen.curve((0.55*nw, nd_), (nw, 0.5*nd_), (nw, 0), 'neck')
        else:
            pen.curve((0.5*nw, nd_), (0.95*nw, 0.4*nd_), (nw, 0), 'neck')
        pen.line(a1.p[0], 'shoulder')
        pen.curve(a1.p[1], a1.p[2], a1.p[3], 'armhole')
        pen.smooth(ctr, 'princess')
        pen.tangent((0, L), (-1, 0.02), (-1, 0), 'hem', k=0.4)
        center = pen.edges()
        pen = Pen(pa)
        pen.curve(a2.p[1], a2.p[2], a2.p[3], 'armhole')
        pen.smooth(h['side_pts'], 'side', t0=(0.05, 1))
        d = np.array(h['side_dir'], float); d /= np.linalg.norm(d)
        pen.tangent((xbp, L), (-d[1], d[0]), (-1, 0), 'hem', k=0.4)
        pen2 = Pen(pa).smooth(sid, 'princess')
        back_edge = pen2.edges()[0].rev()
        side_edges = pen.edges()+[back_edge]
        return h, center, side_edges

    def open_half(edges, ext, side_name):
        """Add a button extension to a half front: centre edges -> opening."""
        e0, en = edges[0], edges[-1]
        top = e0.start
        bot = en.end
        neck = Edge(e0.name, [Seg([P(-ext, top[1]), top])]+e0.segs)
        hem = Edge(en.name, en.segs+[Seg([bot, P(-ext, bot[1])])])
        opening = Edge('opening', [Seg([P(-ext, bot[1]), P(-ext, top[1])])])
        return [neck]+edges[1:-1]+[hem, opening]

    def cb_half(edges):
        e0, en = edges[0], edges[-1]
        return edges+[Edge('cb', [Seg([en.end, e0.start])])]

    refs = dict(front={}, back={})
    center_names = ('neck', 'hem', 'top_c', 'crotch')
    for side in ('front', 'back'):
        facing = side
        note = front_note if side == 'front' else back_note
        if princess and not strap:
            h, ce, se = princess_halves(side)
        else:
            h, ce = plain_half(side)
            se = None
        is_open = side == 'front' and front_open > 0
        is_cb = side == 'back' and cb
        names = {}
        if is_open or is_cb:
            if is_open:
                half_edges = open_half(ce, front_open, side)
                pc = Piece(f'{side}_L', half_edges, fabric, grain, note=note)
                pc2 = pc.mirrored(f'{side}_R')
            else:
                half_edges = cb_half(ce)
                pc = Piece(f'{side}_R', half_edges, fabric, grain, note=note)
                pc2 = pc.mirrored(f'{side}_L')
            G.add(pc, pc2)
            for s, p in ((pc.name[-1], pc), (pc2.name[-1], pc2)):
                for e in p.edges:
                    names[(e.name, s)] = f'{p.name}.{e.name}'
        else:
            full = mirror_full(ce, center_names, facing, split=('neck',) if split_neck else ())
            pc = Piece(side, full, fabric, grain, note=note)
            G.add(pc)
            for e in pc.edges:
                if e.name[-2:] in ('_L', '_R'):
                    names[(e.name[:-2], e.name[-1])] = f'{side}.{e.name}'
                else:
                    names[(e.name, None)] = f'{side}.{e.name}'
        if se is not None:
            sp = Piece(f'{side}_side_{"L" if side == "front" else "R"}', se, fabric, grain, note=note)
            sp2 = sp.mirrored(f'{side}_side_{"R" if side == "front" else "L"}')
            G.add(sp, sp2)
            for p in (sp, sp2):
                s = p.name[-1]
                for e in p.edges:
                    names[('s_'+e.name, s)] = f'{p.name}.{e.name}'
        refs[side] = names
        refs[side+'_h'] = h

    def r(side, base, s):
        n = refs[side]
        return n.get((base, s)) or n.get((base, None))

    out['refs'] = refs
    out['r'] = r
    # shoulder, side, princess, centre back
    for s in 'LR':
        if not strap:
            G.seam(r('front', 'shoulder', s), r('back', 'shoulder', s))
        if princess and not strap:
            G.seam(r('front', 'princess', s), r('front', 's_princess', s))
            G.seam(r('back', 'princess', s), r('back', 's_princess', s))
            G.seam(r('front', 's_side', s), r('back', 's_side', s))
        else:
            G.seam(r('front', 'side', s), r('back', 'side', s))
    if cb:
        out['cb'] = (r('back', 'cb', 'L'), r('back', 'cb', 'R'))

    def armhole(side, s):
        lst = [r(side, 'armhole', s)]
        if princess and not strap:
            lst.append(r(side, 's_armhole', s))
        return lst
    out['armhole'] = {s: (armhole('front', s), armhole('back', s)) for s in 'LR'}

    def hem(side):
        if princess and not strap:
            if side == 'front':
                if front_open:
                    return [r('front', 's_hem', 'R'), r('front', 'hem', 'R'),
                            r('front', 'hem', 'L'), r('front', 's_hem', 'L')]
                return [r('front', 's_hem', 'R'), r('front', 'hem', None), r('front', 's_hem', 'L')]
            if cb:
                return [r('back', 's_hem', 'L'), r('back', 'hem', 'L'),
                        r('back', 'hem', 'R'), r('back', 's_hem', 'R')]
            return [r('back', 's_hem', 'L'), r('back', 'hem', None), r('back', 's_hem', 'R')]
        if side == 'front' and front_open:
            return [r('front', 'hem', 'R'), r('front', 'hem', 'L')]
        if side == 'back' and cb:
            return [r('back', 'hem', 'L'), r('back', 'hem', 'R')]
        return [r(side, 'hem', None)]
    # ring order around the hem for a band below: R side -> CF -> L side -> CB -> R
    out['hem_front'] = hem('front')
    out['hem_back'] = hem('back')
    if not strap:
        if split_neck:
            out['neck_L'] = [r('front', 'neck', 'L'), r('back', 'neck', 'L')]
            out['neck_R'] = [r('back', 'neck', 'R'), r('front', 'neck', 'R')]
        elif front_open:
            bn = [r('back', 'neck', 'L'), r('back', 'neck', 'R')] if cb else [r('back', 'neck', None)]
            out['neck'] = [r('front', 'neck', 'L')]+bn+[r('front', 'neck', 'R')]
        else:
            bn = [r('back', 'neck', 'L'), r('back', 'neck', 'R')] if cb else [r('back', 'neck', None)]
            out['neck'] = [r('front', 'neck', None)]+bn
    else:
        out['top_front'] = [r('front', 'top', 'R'), r('front', 'top_c', None), r('front', 'top', 'L')]
        out['top_back'] = [r('back', 'top', 'L')]+([r('back', 'top_c', 'L'), r('back', 'top_c', 'R')] if cb
                                                     else [r('back', 'top_c', None)])+[r('back', 'top', 'R')]
        out['strap'] = {s: (r('front', 'strap', s), r('back', 'strap', s)) for s in 'LR'}
    if front_open:
        out['opening'] = (r('front', 'opening', 'L'), r('front', 'opening', 'R'))
    if bottom:
        G.seam('front.crotch', 'back.crotch')
        out['leg_L'] = ['front.leg_L', 'back.leg_L']
        out['leg_R'] = ['back.leg_R', 'front.leg_R']
    out['hb_front'] = refs['front_h']['hb']
    out['front_open'] = front_open
    out['L'] = length
    return out


def torso_measures(G, t, m, levels=('bust', 'waist', 'hips')):
    """Register finished girth checks at chest (underarm), waist and hip."""
    ys = dict(bust=t['ad']+5, waist=t['wy'], hips=t['hy'])
    for lv in levels:
        y = ys[lv]
        parts = [p for p in G.pieces.values() if p.name.startswith(('front', 'back')) and 'band' not in p.name]
        if any(y > max(s.end[1] for e in p.edges for s in e.segs)-5 for p in parts):
            continue
        G.measures.append((lv, [(p.name, y) for p in parts], m['bust' if lv == 'bust' else lv],
                           -2*t.get('front_open', 0.0)))


# ---------------------------------------------------------------- sleeve

def sleeve(G, t, side, *, bicep, length, hem, cap_ease=0.0, fabric='main', grain=(0, 1),
           name=None, min_cap=25.0):
    """Symmetric one-piece sleeve whose cap length matches the armhole.
    bicep, hem: finished widths (full circumference) in mm."""
    fr, bk = t['armhole'][side]
    target = (G.lengths(fr)+G.lengths(bk))*(1+cap_ease)/2
    bw = bicep/2

    def half(ch, b=bw):
        return bez_len(P(-b, ch), P(-b+0.38*b, ch-0.08*ch), P(-0.45*b, 0), P(0, 0))
    if half(min_cap) > target:
        bw = solve(lambda b: half(min_cap, b), 20, bw, target)
    ch = solve(lambda c: half(c, bw), min_cap, 500, target)
    hw = min(hem/2, bw)
    pen = Pen((0, 0))
    pen.curve((0.45*bw, 0), (bw-0.38*bw, ch-0.08*ch), (bw, ch), 'cap_P')
    pen.line((hw, length), 'under_P')
    pen.line((-hw, length), 'hem')
    pen.line((-bw, ch), 'under_N')
    pen.curve((-bw+0.38*bw, ch-0.08*ch), (-0.45*bw, 0), (0, 0), 'cap_N')
    front, back = ('N', 'P') if side == 'L' else ('P', 'N')
    ren = {f'cap_{front}': 'cap_front', f'cap_{back}': 'cap_back',
           f'under_{front}': 'under_front', f'under_{back}': 'under_back'}
    edges = [Edge(ren.get(e.name, e.name), e.segs) for e in pen.edges()]
    n = name or f'sleeve_{side}'
    G.add(Piece(n, edges, fabric, grain))
    G.seam(fr, [f'{n}.cap_front'], 'ease' if cap_ease else 'plain')
    G.seam(bk, [f'{n}.cap_back'], 'ease' if cap_ease else 'plain')
    G.seam(f'{n}.under_front', f'{n}.under_back')
    G.measures.append((f'biceps_{side}', [(n, ch+5)], None))
    return n, dict(cap_height=ch, bicep=2*bw)


# ---------------------------------------------------------------- bands, rectangles

def band(G, name, segs, height, *, attach='bottom', ring=True, ratio=1.0, fabric='rib',
         grain=(0, 1), layers=2, kind=None, closure=None, note=''):
    """Rectangular band. segs: list of (label, refs or None, length or None).
    Labeled segments are sewn to refs (in ring order) with the band shortened
    by `ratio` (ratio < 1 stretches the band onto the edge)."""
    parts = []
    for label, refs, ln in segs:
        if refs is not None:
            ln = G.lengths(refs)*ratio
        parts.append((label, refs, ln))
    total = sum(p[2] for p in parts)
    x = 0.0
    att = []
    for label, refs, ln in parts:
        att.append((label, refs, x, x+ln))
        x += ln
    pen = Pen((0, 0))
    if attach == 'top':
        for label, refs, a, b in att:
            pen.line((b, 0), f'top_{label}')
    else:
        pen.line((total, 0), 'top')
    pen.line((total, height), 'end_b')
    if attach == 'bottom':
        for label, refs, a, b in reversed(att):
            pen.line((a, height), f'bottom_{label}')
    else:
        pen.line((0, height), 'bottom')
    pen.line((0, 0), 'end_a')
    G.add(Piece(name, pen.edges(), fabric, grain, layers, note))
    k = kind or ('stretch' if ratio < 0.995 else ('gather' if ratio > 1.005 else 'plain'))
    for label, refs, a, b in att:
        if refs is None:
            continue
        G.seam(refs, f'{name}.{attach}_{label}', k, ratio=round(ratio, 4))
    if ring:
        G.seam(f'{name}.end_a', f'{name}.end_b')
    else:
        if closure:
            G.closures.append(dict(a=f'{name}.end_a', b=f'{name}.end_b', **closure))
        G.fin([f'{name}.end_a', f'{name}.end_b'], 'clean_edge')
    free = 'bottom' if attach == 'top' else 'top'
    G.fin(f'{name}.{free}', 'fold' if layers == 2 else 'clean_edge')
    for label, refs, a, b in att:
        if refs is None:
            G.fin(f'{name}.{attach}_{label}', 'clean_edge')
    return name, total


def rect(name, w, h, names=('top', 'end_b', 'bottom', 'end_a'), **kw):
    pen = Pen((0, 0)).line((w, 0), names[0]).line((w, h), names[1]).line((0, h), names[2]).line((0, 0), names[3])
    return Piece(name, pen.edges(), **kw)


# ---------------------------------------------------------------- trousers

def trousers(G, m, *, inseam_to, eh, ew, kneec=None, hemc=None, rise=0.0, k_crotch=1.0,
             fabric='main', grain=(0, 1), back_rise=25.0, darts=False, note='', waist_girth=None):
    """Four leg pieces front_L/R, back_L/R. inseam_to: hem level below waist
    (outseam length) in mm. kneec, hemc: finished leg girths. rise: shift of
    the waist line (negative = lower)."""
    H = m['hips']*(1+eh)
    W = (waist_girth or m['waist'])*(1+ew)
    hy = m['waist_to_hip']+rise
    cd = m['crotch_depth']+rise
    wf, wb = W/4-10, W/4+10
    hf, hbk = H/4-10, H/4+10
    ef = H/16*k_crotch
    eb = 1.6*ef
    yk = m['waist_to_knee']+rise
    Lh = inseam_to+rise
    short_hem = hemc is not None
    kneec = kneec or m['knee']*1.25
    hemc = hemc or kneec

    def leg(front):
        hip = hf if front else hbk
        ext = ef if front else eb
        xc = (hip-ext)/2
        sgn = -10 if front else 10
        kw = kneec/4+sgn
        hw_ = hemc/4+sgn
        crotch_w = hip+ext
        pts_side, pts_in = [], []
        if Lh > yk+40:
            pts_side.append((xc+kw, yk)); pts_in.append((xc-kw, yk))
            end_side, end_in = (xc+hw_, Lh), (xc-hw_, Lh)
        else:
            t = (Lh-cd)/(yk-cd)
            half_c = crotch_w/2*(1-t)+kw*t
            if short_hem:
                half_c = hw_
            end_side, end_in = (xc+half_c, Lh), (xc-half_c, Lh)
        return hip, ext, xc, pts_side, pts_in, end_side, end_in

    # front left
    hip, ext, xc, ps, pi, es, ei = leg(True)
    waist_side = wf+(12 if darts else 0)
    pen = Pen((8, 0))
    pen.line((waist_side, 0), 'waist')
    side_pts = [(hip, hy)]+([(hip, cd)] if Lh > cd+60 else [])+ps+[es]
    pen.smooth(side_pts, 'side', t0=(0.15, 1), t1=(0, 1))
    pen.line(ei, 'hem')
    pen.smooth(list(reversed(pi))+[(-ext, cd)], 'inseam', t0=(0, -1))
    pen.curve((-0.55*ext, cd), (0, cd-0.45*(cd-hy)), (0, hy), 'cf')
    pen.line((8, 0), 'cf')
    fl = pen.edges()
    inseam_f = [e for e in fl if e.name == 'inseam'][0].length()
    # back right (CB at x=0 side +x)
    hip, ext, xc, ps, pi, es, ei = leg(False)

    def back_edges(dip):
        pen = Pen((25, -back_rise))
        pen.line((wb+(14 if darts else 0), 0), 'waist')
        sp = [(hip, hy)]+([(hip, cd)] if Lh > cd+60 else [])+ps+[es]
        pen.smooth(sp, 'side', t0=(0.15, 1), t1=(0, 1))
        pen.line(ei, 'hem')
        pen.smooth(list(reversed(pi))+[(-ext, cd+dip)], 'inseam', t0=(0, -1))
        pen.curve((-0.5*ext, cd+dip), (0, cd-0.4*(cd-hy)), (0, hy), 'cb')
        pen.line((25, -back_rise), 'cb')
        return pen.edges()
    b0 = back_edges(0)
    inseam_b0 = [e for e in b0 if e.name == 'inseam'][0].length()
    dip = float(np.clip(inseam_b0-(inseam_f-(5 if inseam_f > 150 else 1)), 0, 30))
    br = back_edges(dip)
    fL = Piece('front_L', fl, fabric, grain, note=note)
    bR = Piece('back_R', br, fabric, grain, note=note)
    if darts:
        fL = Piece('front_L', add_dart(fL.edges, 'waist', 0.55, 24, 90), fabric, grain, note=note)
        bR = Piece('back_R', add_dart(bR.edges, 'waist', 0.5, 28, 120), fabric, grain, note=note)
    G.add(fL, fL.mirrored('front_R'), bR, bR.mirrored('back_L'))
    for s in 'LR':
        G.seam(f'front_{s}.side', f'back_{s}.side')
        G.seam(f'front_{s}.inseam', f'back_{s}.inseam', 'ease' if dip > 0 else 'plain')
        if darts:
            G.seam(f'front_{s}.dart_a', f'front_{s}.dart_b')
            G.seam(f'back_{s}.dart_a', f'back_{s}.dart_b')
    G.seam('front_L.cf', 'front_R.cf')
    G.seam('back_L.cb', 'back_R.cb')
    if darts:
        waist = ['back_R.waist_1', 'back_R.waist_2', 'front_R.waist_2', 'front_R.waist_1',
                 'front_L.waist_1', 'front_L.waist_2', 'back_L.waist_2', 'back_L.waist_1']
    else:
        waist = ['back_R.waist', 'front_R.waist', 'front_L.waist', 'back_L.waist']
    pcs = ['front_L', 'front_R', 'back_L', 'back_R']
    G.measures.append(('hips', [(p, hy) for p in pcs], m['hips']))
    G.measures.append(('thigh', [(p, cd+30) for p in ('front_L', 'back_L')], m['thigh']))
    if Lh > yk+40:
        G.measures.append(('knee', [(p, yk) for p in ('front_L', 'back_L')], m['knee']))
    hem = ['front_L.hem', 'back_L.hem']
    return dict(waist=waist, hem_L=['front_L.hem', 'back_L.hem'], hem_R=['back_R.hem', 'front_R.hem'],
                cd=cd, hy=hy, dip=dip)


def add_dart(edges, name, pos, width, depth):
    """Cut a V dart into edge `name` at fraction `pos` of its length.
    The edge must be a single straight line or a single smooth chain; it is
    replaced by name_1, dart_a, dart_b, name_2."""
    out = []
    for e in edges:
        if e.name != name:
            out.append(e)
            continue
        pts = e.sample(64)
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        s = d[-1]*pos

        def at(v):
            return P(np.interp(v, d, pts[:, 0]), np.interp(v, d, pts[:, 1]))
        a, b = at(s-width/2), at(s+width/2)
        c = at(s)
        tang = b-a
        tang /= np.linalg.norm(tang)
        normal = P(-tang[1], tang[0])  # into the piece for a clockwise contour top edge
        apex = c+normal*depth
        # keep the sewn dart edge on the original line: legs equal
        out.append(Edge(f'{name}_1', [Seg([e.start, a])]))
        out.append(Edge('dart_a', [Seg([a, apex])]))
        out.append(Edge('dart_b', [Seg([apex, b])]))
        out.append(Edge(f'{name}_2', [Seg([b, e.end])]))
    return out


# ---------------------------------------------------------------- skirts

def skirt_half(m, *, length, ew, eh, flare, darts=0, dart_depth=100.0, side_lift=8.0, rise=0.0,
               front=True, waist_girth=None):
    W = (waist_girth or m['waist'])*(1+ew)/4+(-8 if front else 8)
    H = m['hips']*(1+eh)/4+(-8 if front else 8)
    hy = m['waist_to_hip']+rise
    hem_x = H+flare
    if length < hy:
        hem_x = W+(H-W)*length/hy+flare
    s = H-W
    side_take = min(0.5*s, 30) if darts else s
    dart_w = (s-side_take)/max(darts, 1) if darts else 0
    W_draft = W+(s-side_take)
    ang = math.atan2(hem_x-H, max(1, length-hy))
    rise_h = float(np.clip(0.5*hem_x*math.tan(ang), -5, 80))
    pen = Pen((0, 0))
    pen.tangent((W_draft, -side_lift), (1, 0), (1, -0.15), 'waist', k=0.4)
    pts = ([(H, hy)] if length > hy+20 else [])+[(hem_x, length-rise_h)]
    pen.smooth(pts, 'side', t0=(0.25, 1))
    d = np.array([hem_x-(H if length > hy+20 else W_draft), length-(hy if length > hy+20 else 0)])
    d /= np.linalg.norm(d)
    pen.tangent((0, length), (-d[1], d[0]), (-1, 0), 'hem', k=0.4)
    edges = pen.edges()
    if darts:
        edges = add_dart(edges, 'waist', 0.45, dart_w, dart_depth)
    return edges


# ---------------------------------------------------------------- briefs and bodysuits

def briefs(G, m, *, top_f, e, side_h, front_len, back_len, gusset=(60, 75, 130), back_width_k=1.0,
           thong=False, fabric='main', gusset_fabric='gusset', note=''):
    """Front, back and gusset. top_f: position of the top edge between waist
    (0) and hips (1). e: girth ease (negative for stretch). side_h: side seam
    height. front_len, back_len: centre lengths from top edge to gusset seam."""
    C = (m['waist']+(m['hips']-m['waist'])*top_f)*(1+e)
    wf = C/2-30
    wb = C/2+30
    gf, gb, gl = gusset

    def half(w, ln, gw, back):
        pen = Pen((0, 0))
        pen.line((w/2, 0), 'top')
        pen.line((w/2-4, side_h), 'side')
        if back and thong:
            pen.tangent((gw/2, ln), (-0.9, 0.4), (-0.05, 1), 'leg', k=0.45)
        elif back:
            pen.tangent((gw/2, ln), (-0.1, 1), (-0.6, 1), 'leg', k=0.55)
        else:
            pen.tangent((gw/2, ln), (-0.95, 0.35), (-0.1, 1), 'leg', k=0.5)
        pen.line((0, ln), 'bottom')
        return pen.edges()
    gwb = 22 if thong else gb
    f = mirror_full(half(wf, front_len, gf, False), ('top', 'bottom'), 'front')
    b = mirror_full(half(wb*back_width_k, back_len, gwb, True), ('top', 'bottom'), 'back')
    G.add(Piece('front', f, fabric, note=note), Piece('back', b, fabric, note=note))
    # gusset: front end width gf, back end width gwb, concave sides
    pen = Pen((-gf/2, 0))
    pen.line((gf/2, 0), 'front_end')
    pen.curve((gf/2-8, gl*0.35), (gwb/2-6, gl*0.7), (gwb/2, gl), 'leg_L')
    pen.line((-gwb/2, gl), 'back_end')
    pen.curve((-gwb/2+6, gl*0.7), (-gf/2+8, gl*0.35), (-gf/2, 0), 'leg_R')
    G.add(Piece('gusset', pen.edges(), gusset_fabric, layers=2, note='двойная ластовица'))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
    G.seam('front.bottom', 'gusset.front_end')
    G.seam('gusset.back_end', 'back.bottom')
    G.measures.append(('top', [('front', 5), ('back', 5)], C/(1+e) if e != -1 else None))
    return dict(top=['front.top', 'back.top'],
                leg_L=['front.leg_L', 'gusset.leg_L', 'back.leg_L'],
                leg_R=['back.leg_R', 'gusset.leg_R', 'front.leg_R'], C=C)


# ---------------------------------------------------------------- bras

def triangle_cups(G, m, *, base, height, apex_w=14, fabric='main', note=''):
    """Two triangle cups. base: bottom width. Returns refs."""
    names = {}
    for s in 'LR':
        pen = Pen((0, height))
        x_apex = base*0.38
        pen.tangent((x_apex-apex_w/2, 0), (0.25, -1), (0.35, -1), 'inner', k=0.3)
        pen.line((x_apex+apex_w/2, 0), 'apex')
        pen.tangent((base, height), (0.55, 1), (0.75, 1), 'outer', k=0.3)
        pen.curve((base*0.7, height+6), (base*0.3, height+6), (0, height), 'bottom')
        p = Piece(f'cup_{s}', pen.edges(), fabric, note=note)
        if s == 'R':
            p = p.mirrored('cup_R')
        G.add(p)
    return dict(bottom_L='cup_L.bottom', bottom_R='cup_R.bottom')


def underwire_cups(G, m, *, fabric='foam', frame_fabric='main', wing_fabric='mesh'):
    """Two-piece horizontal-seam cups in a frame with U wire lines."""
    Lw = 0.25*m['underbust']+20
    Ls = 0.82*Lw
    # lower cup
    names = []
    for s in 'LR':
        dep = solve(lambda d: bez_len(P(Ls, 0), P(Ls*0.95, d), P(Ls*0.05, d), P(0, 0)), 1, 300, Lw)
        pen = Pen((0, 0))
        pen.curve((Ls*0.35, -10), (Ls*0.65, -10), (Ls, 0), 'top')
        pen.curve((Ls*0.95, dep), (Ls*0.05, dep), (0, 0), 'wire')
        lower = Piece(f'lower_cup_{s}', pen.edges(), fabric, grain=(1, 0), note='формованный поролон, вид снаружи')
        ls = lower.edge('top').length()
        hu = 0.42*Lw+0.25*(m['bust']-m['underbust'])
        pen = Pen((0, 0))
        pen.line((4, -38), 'inner')
        pen.tangent((Ls*0.78-6, -hu), (1, -0.55), (1, -0.35), 'neck', k=0.4)
        pen.line((Ls*0.78+6, -hu), 'strap')
        Lu = 0.9*Ls
        pen.tangent((Lu, 0), (0.4, 1), (0.25, 1), 'outer', k=0.35)
        upper_arc = solve(lambda a: bez_len(P(Lu, 0), P(Lu*0.7, a), P(Lu*0.3, a), P(0, 0)), 0, 80, ls)
        pen.curve((Lu*0.7, upper_arc), (Lu*0.3, upper_arc), (0, 0), 'bottom')
        upper = Piece(f'upper_cup_{s}', pen.edges(), fabric, grain=(1, 0), note='формованный поролон')
        if s == 'R':
            lower = lower.mirrored('lower_cup_R')
            upper = upper.mirrored('upper_cup_R')
        G.add(lower, upper)
        G.seam(f'lower_cup_{s}.top', f'upper_cup_{s}.bottom')
    # frame
    gore = 16
    wire_w = 0.62*Lw
    D = solve(lambda d: bez_len(P(0, 0), P(0, d), P(wire_w, d), P(wire_w, 0)), 5, 300, Lw)
    Hf = D+14
    band = m['underbust']*0.9
    end_h = 40
    xc = band/2
    x_ri, x_li = xc-gore/2, xc+gore/2
    x_ro, x_lo = x_ri-wire_w, x_li+wire_w
    att = 12
    pen = Pen((0, Hf-end_h))
    pen.line((att, Hf-end_h-3), 'strap_R')
    pen.tangent((x_ro, 0), (1, -0.2), (1, -0.6), 'wing_R', k=0.4)
    pen.curve((x_ro, D), (x_ri, D), (x_ri, 0), 'wire_R')
    pen.line((x_li, 0), 'gore')
    pen.curve((x_li, D), (x_lo, D), (x_lo, 0), 'wire_L')
    pen.tangent((band-att, Hf-end_h-3), (1, 0.6), (1, 0.2), 'wing_L', k=0.4)
    pen.line((band, Hf-end_h), 'strap_L')
    pen.line((band, Hf), 'end_b')
    pen.line((0, Hf), 'bottom')
    pen.line((0, Hf-end_h), 'end_a')
    G.add(Piece('frame', pen.edges(), frame_fabric, grain=(1, 0), layers=2,
                note='центр и косточки из плотного полотна, крылья из сетки; концы застёгиваются крючками',
                stiff=['wire_L', 'wire_R']))
    for s in 'LR':
        G.seam(f'frame.wire_{s}', f'lower_cup_{s}.wire')
    G.closures.append(dict(a='frame.end_a', b='frame.end_b', type='hooks', overlap_mm=20,
                           note='для симуляции можно сварить как шов'))
    G.fin(['frame.end_a', 'frame.end_b'], 'clean_edge')
    G.measures.append(('underbust', [('frame', Hf-5)], m['underbust']))
    return dict(strap_front={s: f'upper_cup_{s}.strap' for s in 'LR'},
                strap_back={s: f'frame.strap_{s}' for s in 'LR'}, D=D, Lw=Lw)


def straps(G, pairs, length, width=12, fabric='elastic', name='strap'):
    for s, (front_ref, back_ref) in pairs.items():
        p = rect(f'{name}_{s}', width, length, ('end_back', 'side_a', 'end_front', 'side_b'),
                 fabric=fabric, grain=(0, 1))
        G.add(p)
        G.seam(front_ref, f'{name}_{s}.end_front')
        G.seam(back_ref, f'{name}_{s}.end_back')
        G.fin([f'{name}_{s}.side_a', f'{name}_{s}.side_b'], 'clean_edge')


# ---------------------------------------------------------------- hood

def hood(G, t, *, height=360, depth=250, fabric='main'):
    neck = G.lengths(t['neck_L'])
    pen = Pen((0, 14))
    # face edge goes down the front, neck edge goes back, seam goes up and over
    pen.line((0, height), 'face')
    # neck edge from front to back, solved to the neckline length
    def neck_len(w):
        return bez_len(P(0, height), P(w*0.4, height+18), P(w*0.8, height-10), P(w, height-30))
    w = solve(neck_len, 50, 400, neck)
    pen.curve((w*0.4, height+18), (w*0.8, height-10), (w, height-30), 'neck')
    pen.curve((w+40, height*0.55), (depth*0.95, 0), (depth*0.45, -6), 'back')
    pen.curve((depth*0.2, -8), (0, 0), (0, 14), 'back')
    hl = Piece('hood_L', pen.edges(), fabric, grain=(0, 1))
    # The contour above runs counter clockwise: orient() inside Piece fixes it.
    G.add(hl, hl.mirrored('hood_R'))
    G.seam('hood_L.back', 'hood_R.back')
    G.seam(t['neck_L'], 'hood_L.neck')
    G.seam(t['neck_R'], 'hood_R.neck')
    G.fin(['hood_L.face', 'hood_R.face'], 'hem', width_mm=25, note='кулиса со шнуром')
