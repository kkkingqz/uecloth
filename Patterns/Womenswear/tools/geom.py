"""Plane geometry for net-line patterns. All coordinates in mm, y points down.

A piece is a closed contour made of named edges. Each edge is a chain of
segments: a line (2 points) or a cubic Bezier (4 points). Every finished piece
is oriented the same way (clockwise on screen, positive shoelace area with y
down) and drawn as seen from the outside of the garment. With that convention
two edges sewn together always run in opposite directions.
"""
import math
import numpy as np

K_ARC = 0.5522847498


def P(x, y):
    return np.array([float(x), float(y)])


class Seg:
    __slots__ = ('p',)

    def __init__(self, pts):
        self.p = [np.asarray(q, float) for q in pts]
        assert len(self.p) in (2, 4)

    @property
    def start(self):
        return self.p[0]

    @property
    def end(self):
        return self.p[-1]

    def at(self, t):
        t = np.asarray(t, float)[..., None]
        if len(self.p) == 2:
            return (1 - t) * self.p[0] + t * self.p[1]
        a, b, c, d = self.p
        return (1-t)**3*a + 3*(1-t)**2*t*b + 3*(1-t)*t*t*c + t**3*d

    def sample(self, n=48):
        if len(self.p) == 2:
            return np.array(self.p)
        return self.at(np.linspace(0, 1, n + 1))

    def length(self):
        q = self.sample(96)
        return float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())

    def rev(self):
        return Seg(self.p[::-1])

    def mir(self):
        return Seg([P(-q[0], q[1]) for q in self.p])

    def split(self, t):
        if len(self.p) == 2:
            m = self.at(t)
            return Seg([self.p[0], m]), Seg([m, self.p[1]])
        a, b, c, d = self.p
        ab, bc, cd = a+(b-a)*t, b+(c-b)*t, c+(d-c)*t
        abc, bcd = ab+(bc-ab)*t, bc+(cd-bc)*t
        m = abc+(bcd-abc)*t
        return Seg([a, ab, abc, m]), Seg([m, bcd, cd, d])

    def ops(self):
        if len(self.p) == 2:
            return ['line', rnd(self.p[1])]
        return ['curve', rnd(self.p[1]), rnd(self.p[2]), rnd(self.p[3])]


def rnd(p):
    return [round(float(p[0]), 2), round(float(p[1]), 2)]


class Edge:
    def __init__(self, name, segs):
        self.name = name
        self.segs = list(segs)

    @property
    def start(self):
        return self.segs[0].start

    @property
    def end(self):
        return self.segs[-1].end

    def length(self):
        return sum(s.length() for s in self.segs)

    def rev(self, name=None):
        return Edge(name or self.name, [s.rev() for s in reversed(self.segs)])

    def mir(self, name=None):
        return Edge(name or self.name, [s.mir() for s in self.segs])

    def sample(self, n=48):
        pts = [self.segs[0].start[None]]
        for s in self.segs:
            pts.append(s.sample(n)[1:])
        return np.vstack(pts)

    def ops(self):
        return [['move', rnd(self.start)]] + [s.ops() for s in self.segs]


class Pen:
    """Draw a chain of named segments from a start point."""

    def __init__(self, start):
        self.cur = P(*start)
        self.items = []  # (name, Seg)

    def line(self, to, name):
        to = P(*to)
        if np.linalg.norm(to - self.cur) > 1e-6:
            self.items.append((name, Seg([self.cur, to])))
        self.cur = to
        return self

    def curve(self, c1, c2, to, name):
        to = P(*to)
        self.items.append((name, Seg([self.cur, P(*c1), P(*c2), to])))
        self.cur = to
        return self

    def tangent(self, to, t0, t1, name, k=0.38):
        """Bezier with unit tangent directions t0 (leaving) and t1 (arriving)."""
        to = P(*to)
        d = np.linalg.norm(to - self.cur) * k
        t0 = np.asarray(t0, float); t0 = t0/np.linalg.norm(t0)
        t1 = np.asarray(t1, float); t1 = t1/np.linalg.norm(t1)
        return self.curve(self.cur + t0*d, to - t1*d, to, name)

    def smooth(self, pts, name, t0=None, t1=None):
        """Catmull-Rom spline through pts (current point first)."""
        Q = [self.cur] + [P(*p) for p in pts]
        n = len(Q)
        if n == 2:
            if t0 is None and t1 is None:
                return self.line(Q[1], name)
        m = []
        for i in range(n):
            if i == 0:
                v = (Q[1]-Q[0]) if t0 is None else np.asarray(t0, float)/np.linalg.norm(t0)*np.linalg.norm(Q[1]-Q[0])
            elif i == n-1:
                v = (Q[-1]-Q[-2]) if t1 is None else np.asarray(t1, float)/np.linalg.norm(t1)*np.linalg.norm(Q[-1]-Q[-2])
            else:
                v = (Q[i+1]-Q[i-1])/2
            m.append(v)
        for i in range(n-1):
            self.curve(Q[i]+m[i]/3, Q[i+1]-m[i+1]/3, Q[i+1], name)
        return self

    def arc(self, center, radius, a0, a1, name, steps=None):
        """Circular arc, angles in radians (math sense on the y-down plane)."""
        c = P(*center)
        span = a1 - a0
        k = max(1, int(math.ceil(abs(span)/(math.pi/2)-1e-9))) if steps is None else steps
        h = span/k
        for i in range(k):
            b0, b1 = a0+i*h, a0+(i+1)*h
            p0 = c+radius*P(math.cos(b0), math.sin(b0))
            p1 = c+radius*P(math.cos(b1), math.sin(b1))
            L = 4/3*math.tan(h/4)*radius
            d0 = P(-math.sin(b0), math.cos(b0))*L
            d1 = P(-math.sin(b1), math.cos(b1))*L
            if np.linalg.norm(p0-self.cur) > 1e-3:
                self.line(p0, name)
            self.curve(p0+d0, p1-d1, p1, name)
        return self

    def edges(self):
        out = []
        for name, s in self.items:
            if out and out[-1].name == name:
                out[-1].segs.append(s)
            else:
                out.append(Edge(name, [s]))
        return out


def polygon(edges, n=24):
    pts = [e.sample(n)[:-1] for e in edges]
    return np.vstack(pts)


def signed_area(edges):
    q = polygon(edges)
    x, y = q[:, 0], q[:, 1]
    return 0.5*float(np.sum(x*np.roll(y, -1) - np.roll(x, -1)*y))


def orient(edges):
    """Clockwise on screen (positive area with y down)."""
    if signed_area(edges) < 0:
        return [e.rev() for e in reversed(edges)]
    return edges


SIDE = {'front': {'P': 'L', 'N': 'R'}, 'back': {'P': 'R', 'N': 'L'}}


def mirror_full(half, center, facing, split=()):
    """Turn a half outline (x >= 0, from the top of the centre line to its
    bottom) into a full symmetric piece. Edges listed in `center` touch the
    centre line and are merged unless named in `split`. Other edges get the
    wearer side suffix _L or _R according to the facing of the piece."""
    sm = SIDE[facing]
    seq = [(e, 'P') for e in half] + [(e.mir().rev(), 'N') for e in reversed(half)]
    items = []
    for e, s in seq:
        if e.name in center and e.name not in split:
            items.append(Edge(e.name, e.segs))
        else:
            items.append(Edge(f'{e.name}_{sm[s]}', e.segs))
    # merge neighbours with identical names (centre edges)
    merged = []
    for e in items:
        if merged and merged[-1].name == e.name:
            merged[-1].segs += e.segs
        else:
            merged.append(Edge(e.name, list(e.segs)))
    if len(merged) > 1 and merged[0].name == merged[-1].name:
        last = merged.pop()
        merged[0] = Edge(last.name, last.segs + merged[0].segs)
    return orient(merged)


def mirror_piece_edges(edges, swap=True):
    """Mirror a non symmetric piece (e.g. a left leg into a right leg)."""
    out = []
    for e in reversed(edges):
        name = e.name
        if swap:
            if name.endswith('_L'):
                name = name[:-2]+'_R'
            elif name.endswith('_R'):
                name = name[:-2]+'_L'
        out.append(e.mir().rev(name))
    return orient(out)


def width_at(edges, y):
    """Horizontal extent of the contour at height y (min x, max x)."""
    q = polygon(edges, 64)
    a, b = q, np.roll(q, -1, axis=0)
    sel = (a[:, 1]-y)*(b[:, 1]-y) <= 0
    sel &= abs(a[:, 1]-b[:, 1]) > 1e-9
    if not sel.any():
        return None
    t = (y-a[sel, 1])/(b[sel, 1]-a[sel, 1])
    x = a[sel, 0]+t*(b[sel, 0]-a[sel, 0])
    return float(x.min()), float(x.max())


def cross2(a, b):
    return a[..., 0]*b[..., 1]-a[..., 1]*b[..., 0]


def self_intersections(edges, n=24):
    q = polygon(edges, n)
    m = len(q)
    a, b = q, np.roll(q, -1, axis=0)
    count = 0
    for i in range(m):
        p1, p2 = a[i], b[i]
        j = np.arange(i+2, m)
        if i == 0:
            j = j[j != m-1]
        if not len(j):
            continue
        p3, p4 = a[j], b[j]
        d1 = cross2(p2-p1, p3-p1)
        d2 = cross2(p2-p1, p4-p1)
        d3 = cross2(p4-p3, p1-p3)
        d4 = cross2(p4-p3, p2-p3)
        hit = (d1*d2 < -1e-9) & (d3*d4 < -1e-9)
        count += int(hit.sum())
    return count


def area(edges):
    return abs(signed_area(edges))


def bez_len(p0, c1, c2, p1):
    return Seg([p0, c1, c2, p1]).length()


def solve(f, lo, hi, target, it=60):
    """Bisection for increasing f."""
    for _ in range(it):
        mid = (lo+hi)/2
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


def mid_point(edge):
    """Point at half the arc length of an edge."""
    q = edge.sample(32)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    h = d[-1]/2
    return np.array([np.interp(h, d, q[:, 0]), np.interp(h, d, q[:, 1])])
