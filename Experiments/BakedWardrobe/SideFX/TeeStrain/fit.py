"""Static feasibility search only. Extend the P1.3 LBFGS fit to allow finite skin depth."""

import ctypes as ct
import sys
from pathlib import Path

import numpy as np
import torch
from model import Model, table
from shape import Probe, neighbours
from shell import patch

here = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(here / "../PPFTee"), str(here / "ChestResponse")]
from analyze import Checker
from initial import inverse, sigma
from measure_response import area_vector, surface_change

torch.set_num_threads(1)
p0, p1, src = map(Path, sys.argv[1:4])
m = Model(p0, p1, "S")
g = m.g
data = np.load(src / "S/input.npz")
ids, f, free, _ = patch(data)
phase = int(sys.argv[4])
body = data["body"][phase] * 100
base = body[ids]
tri = m.tri
x, y, z = (data["body"][0, ids] * 100).T
# Diagnostic depth allowances in cm. Binary template shared with the Vellum torso.
cap = np.where((abs(x) < 15) & (y < -8) & (z > 17) & (z < 36), 4.0, np.where(abs(x) > 16, 1.4, 2.0))
cap[~free] = 0
if "--fixed" in sys.argv:
    cap[:] = 0
    free[:] = False
start = data["start"] * 100
if phase:
    start = np.load(src.parent / "S_grip/trajectory.npz")["shirt"][phase + 30].astype(float) * 100
rest = data["rest"] * 100
key = inverse(rest, g.tri)
probe = Probe(Path.cwd(), m)
checker = Checker(Path.cwd(), g, m.tri)
lib = ct.CDLL(str(Path("skin.so").resolve()))
lib.added.argtypes = [ct.c_int] + [ct.c_void_p] * 4
changed = np.zeros(len(body), "f")
changed[ids[free]] = 1


def tensor(a):
    return torch.as_tensor(a, dtype=torch.double)


def idx(a):
    return torch.as_tensor(a, dtype=torch.long)


def edges(i):
    return np.unique(np.sort(np.vstack([i[:, [j, j - 1]] for j in range(3)]), axis=1), axis=0)


def volume(t):
    a, b, c = t.unbind(1)
    return (a * torch.linalg.cross(b, c)).sum() / 6


q0 = tensor(base)
s0 = tensor(start)
t = idx(g.tri)
e = idx(g.edges)
h = idx(f)
l = idx(edges(f))
inv = tensor(key)
uv = tensor(g.inv)
v0 = volume(q0[h])
normal = tensor(area_vector(base[f]))
coeff = normal / normal.square().sum(1)[:, None]
q = torch.zeros_like(q0, requires_grad=True)
s = s0.clone().requires_grad_()


def samples():
    return torch.cat((s, s[t].mean(1), s[e].mean(1)))


def deform():
    return q * tensor(free)[:, None]


def measure(pred):
    a, b = pred.unbind(1)
    aa, bb = a.square().sum(1), b.square().sum(1)
    return (aa + bb + torch.sqrt((aa - bb) ** 2 + 4 * (a * b).sum(1) ** 2 + 1.0e-16)) * 0.5


rows = []
ia, ib = map(idx, neighbours(g.tri))
previous = tensor(area_vector(start[g.tri]))
unit = previous / torch.linalg.vector_norm(previous, dim=1)[:, None]
for step, w in enumerate((3, 10, 30, 100, 300, 1000, 3000, 6000, 12000, 24000)):
    skin = body.copy()
    ref = deform().detach()
    skin[ids] += ref.numpy()
    pts = samples().detach()
    pos, n = probe.planes(skin, pts)
    # Linearize changes of the closest surface over this iteration only.
    near = []
    weights = []
    for chunk in pos.split(512):
        dist, j = torch.cdist(chunk, q0 + ref).topk(3, largest=False)
        u = 1 / (dist.square() + 0.001)
        near.append(j)
        weights.append(u / u.sum(1, keepdim=True))
    ne = torch.cat(near)
    weight = torch.cat(weights)[:, :, None]
    opt = torch.optim.LBFGS([s, q], max_iter=130, history_size=35, line_search_fn="strong_wolfe")

    def loss(opt=opt, pos=pos, ref=ref, ne=ne, weight=weight, n=n, w=w):
        opt.zero_grad()
        skin_delta = deform()
        st = s[t]
        dx = st[:, 1:] - st[:, :1]
        grad = inv @ dx
        axis = (uv @ dx).square().sum(2)
        # Maintain usable area and orientation of every panel relative to its posed seed.
        cross = torch.linalg.cross(grad[:, 0], grad[:, 1])
        area = torch.linalg.vector_norm(cross, dim=1)
        if "--regular" in sys.argv or "--smooth" in sys.argv:
            facing = (cross * unit).sum(1)
        pos1 = pos + ((skin_delta - ref)[ne] * weight).sum(1)
        cost = w * (
            torch.relu(measure(grad) - 1.018**2).square().sum()
            + torch.relu(axis - 1.018**2).square().sum()
        )
        if "--regular" in sys.argv or "--smooth" in sys.argv:
            cost += w * (
                torch.relu(0.74 - area).square().sum() + torch.relu(0.22 - facing).square().sum()
            )
        if "--smooth" in sys.argv:
            normals = cross / area[:, None].clamp_min(1e-10)
            cost += 0.18 * (normals[ia] - normals[ib]).square().sum()
            cost += w * torch.relu(0.35 - facing).square().sum()
        cost += w * torch.relu(measure(uv @ dx) - 1.018**2).square().sum()
        cost += w * torch.relu(0.23 - ((samples() - pos1) * n).sum(1)).square().sum()
        cost += (
            0.006 * (s - s0).square().sum()
            + 0.04 * (grad @ grad.transpose(1, 2) - torch.eye(2)).square().sum()
        )
        d = skin_delta[l[:, 0]] - skin_delta[l[:, 1]]
        cost += 0.01 * skin_delta.square().sum() + 0.25 * d.square().sum()
        cost += w * torch.relu(torch.linalg.vector_norm(skin_delta, dim=1) - tensor(cap)).square().sum()
        actual = (q0 + skin_delta)[h]
        a, b, c = actual.unbind(1)
        ratio = (torch.linalg.cross(b - a, c - a) * coeff).sum(1) * 0.5
        cost += w * torch.relu(0.38 - ratio).square().sum()
        cost += 0.1 * w * ((volume(actual) - v0) / 160).square()
        cost.backward()
        return cost

    opt.step(loss)
    shirt = s.detach().numpy()
    skin = body.copy()
    skin[ids] += deform().detach().numpy()
    sig = sigma(shirt, g, key)
    peak = g.stretch(shirt).max(1)
    main = sigma(shirt, g, g.inv)
    current = np.linalg.norm(skin[ids] - base, axis=1)
    hits, folds, orig = checker.check(shirt, skin, body)
    added = lib.added(len(tri), tri.ctypes.data, body.ctypes.data, skin.ctypes.data, changed.ctypes.data)
    row = dict(
        step=step,
        over=int((np.maximum(main, sig) > 1.02).sum()),
        max_axis=peak.max(),
        max_uv=main.max(),
        max_principal=sig.max(),
        hits=hits,
        folds=folds,
        added=added,
        through_original=orig,
        max_mm=current.max() * 10,
        depth_excess_mm=max(0, (current - cap).max() * 10),
        **surface_change(base[f], skin[ids][f]),
    )
    row = {k: round(float(v), 6) if isinstance(v, np.floating) else v for k, v in row.items()}
    print(row, flush=True)
    rows.append(row)
    np.savez(f"fit_{step}.npz", skin=skin, shirt=shirt)
    table(Path("fit.csv"), rows)
checker.close()
