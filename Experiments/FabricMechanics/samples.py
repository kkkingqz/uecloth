"""Small, fixed contrasts for card 01. Lengths in cm, forces in N."""
import json
import struct
import sys
from pathlib import Path

import numpy as np


def strain(x, tri, uv):
    edges = x[..., tri[:, 1:], :] - x[..., tri[:, :1], :]
    gradient = np.linalg.inv(uv[:, 1:] - uv[:, :1]) @ edges
    gram = gradient @ gradient.swapaxes(-1, -2)
    a, b, c = gram[..., 0, 0], gram[..., 1, 1], gram[..., 0, 1]
    principal = np.sqrt((a + b + np.hypot(a - b, 2*c)) / 2)
    shear = np.degrees(np.arcsin(np.clip(c / np.sqrt(a*b), -1, 1)))
    return principal, np.sqrt(a), np.sqrt(b), shear


def check():
    p = np.array([[0., 0], [6, 0], [0, 24], [6, 24]])
    t = np.array([[0, 1, 2], [2, 1, 3]])
    for u, v, h in [(1, 1, 0), (1.02, 1, 0), (1, 1.15, 0), (1, 1, .2), (1.1, .9, -.1)]:
        f = np.array([[u, 0, 0], [h, v, 0]])
        # Rotate into a tilted plane and translate.
        rot = np.array([[.6, 0, .8], [0, 1, 0], [-.8, 0, .6]])
        observed = strain(p @ f @ rot + [5, -3, 13], t, p[t])
        expected = [np.linalg.svd(f, compute_uv=False)[0], u, np.hypot(h, v), np.degrees(np.arctan2(h, v))]
        np.testing.assert_allclose(observed, np.repeat(np.array(expected)[:, None], 2, 1), rtol=0, atol=1e-10)
        print('analytic', u, v, h, *np.array(observed)[:, 0])
    assert (strain(p @ np.diag([1., 1.15]), t, p[t])[0] > 1.1).all()


def grid(nx, ny, width, length, perimeter=0, offset=0):
    j, i = np.mgrid[:ny+1, :nx+1]
    u, v = i * width/nx, j * length/ny
    uv = np.stack([u, v], -1)
    if perimeter:
        r = perimeter/(2*nx*np.sin(np.pi/nx))
        xyz = np.stack([r*np.cos(2*np.pi*i/nx), r*np.sin(2*np.pi*i/nx), offset-v], -1)[:, :-1]
    else:
        xyz = np.stack([u, u*0, -v], -1)
    ids = np.arange(xyz.size//3).reshape(ny+1, -1)
    if perimeter:
        ids = np.column_stack([ids, ids[:, 0]])
    faces, corners = [], []
    for y in range(ny):
        for x in range(nx):
            for f in [[0, 1, 2], [2, 1, 3]]:
                faces.append(ids[y:y+2, x:x+2].ravel()[f])
                corners.append(uv[y:y+2, x:x+2].reshape(4, 2)[f])
    return xyz.reshape(-1, 3), np.array(faces), np.array(corners)


def sample(folder, name, *, cap=.02, force=.32, angle=0, multiplier=1, warp=100, seam=False,
           fine=False, ramp=45, sub=2, iterations=4, bend=.25, gravity=False, lift=False,
           cantilever=False, conflict=False, ring=0, grip=False, passes=0):
    config = {k: v for k, v in locals().items() if k != 'folder'}
    nx, ny = (32, 6) if ring else (8, 32) if fine else (4, 16)
    columns = nx if ring else nx+1
    if ring:
        x, tri, uv = grid(nx, ny, 30, 6, ring + 3.2)
        body, faces, _ = grid(nx, 30, ring, 30, ring, 12)
    else:
        x, tri, uv = grid(nx, ny, 6, 24)
        body, faces = [], []
    if cantilever:
        x[:, 1], x[:, 2] = -x[:, 2], 0
    if seam:
        uv[uv[:, :, 1].mean(axis=1) > 12] += [9, -12]
    a = np.radians(angle)
    uv = uv @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    limits = np.full(len(x), 150.)
    weights = np.zeros(len(x))
    if not ring or grip:
        limits[:columns*(2 if cantilever else 1)] = 0
    phase = np.arange(360) % 180 + 1
    envelope = np.clip(np.minimum(phase/ramp, (120-phase)/45), 0, 1)
    drive = np.zeros((360, 2))
    if conflict:
        limits[-columns:] = 0
        weights[-columns:] = 1
        drive[:, 1] = -3.6*envelope
    elif lift:
        weights[:columns] = 1
        drive[:, 1] = 5*envelope
    elif not gravity and not ring:
        weights[-columns:] = 1/nx
        weights[[-columns, -1]] *= .5
        drive[:, 0] = force*envelope
    file = folder / (name+'.sample')
    with file.open('xb') as stream:
        stream.write(struct.pack('<9i6f', len(x), len(tri), len(body), len(faces), 360, sub,
                                 iterations, passes, 3, -981 if gravity else 0, cap,
                                 warp*multiplier, 100*multiplier, 40*multiplier, bend))
        for array in [x, tri, uv, limits, weights, body, faces, drive]:
            np.asarray(array, dtype='<u4' if array is tri or array is faces else '<f4').tofile(stream)
    file.with_suffix('.json').write_text(json.dumps(dict(config, columns=columns), indent=2))


def prepare(folder, series):
    check()
    if series == 'small':
        def small(name, **kw):
            sample(folder, name, force=.004, **kw)
        small('30_base')
        small('31_limit10', cap=.10)
        small('32_stiff', multiplier=4)
        small('33_sub4', sub=4)
        small('34_sub8', sub=8)
        small('35_iter8', iterations=8)
        small('36_fine', fine=True)
        small('37_fast', ramp=5)
        small('38_warp400', warp=400)
        small('39_weft_warp400', angle=90, warp=400)
        small('40_bias', angle=45)
        small('41_project', passes=12)
        small('42_project8', passes=12, sub=8)
        small('43_gravity8', gravity=True, sub=8)
        small('44_weight_project', gravity=True, passes=12)
        small('45_weight_project8', gravity=True, passes=12, sub=8)
        small('46_fine8', fine=True, sub=8)
        small('47_warp400_8', warp=400, sub=8)
        small('48_weft_warp400_8', angle=90, warp=400, sub=8)
        small('49_bias8', angle=45, sub=8)
        small('50_lift8', gravity=True, lift=True, sub=8)
        for i, ring in enumerate([28, 30.5]):
            small(f'5{1+i}_band', ring=ring, cap=.1)
            small(f'5{3+i}_band_project', ring=ring, cap=.1, passes=12)
        return
    if series == 'projection':
        def project(name, **kw):
            sample(folder, name, passes=12, **kw)
        project('21_limit2')
        project('22_limit10', cap=.10)
        project('23_fast', ramp=5)
        project('24_fine', fine=True)
        project('25_conflict', conflict=True, cap=.10)
        for i, ring in enumerate([30, 33, 34.5]):
            project(f'{26+i}_band', ring=ring, cap=.10)
        return
    sample(folder, '01_limit2')
    sample(folder, '02_limit10', cap=.10)
    sample(folder, '03_stiff', multiplier=4)
    sample(folder, '04_idle', force=0)
    sample(folder, '05_quarter', force=.08)
    sample(folder, '06_weft', angle=90)
    sample(folder, '07_bias', angle=45)
    sample(folder, '08_warp400', warp=400)
    sample(folder, '09_weft_warp400', angle=90, warp=400)
    sample(folder, '10_seam', seam=True)
    sample(folder, '11_fast', ramp=5)
    sample(folder, '12_fine', fine=True)
    sample(folder, '13_substeps', sub=4)
    sample(folder, '14_iterations', iterations=8)
    sample(folder, '15_conflict', cap=.10, conflict=True)
    sample(folder, '16_hanging', gravity=True)
    sample(folder, '17_lift', gravity=True, lift=True)
    sample(folder, '18_bend', gravity=True, cantilever=True)
    sample(folder, '19_soft', gravity=True, cantilever=True, bend=.01)
    for i, ring in enumerate([30, 33, 34.5]):
        sample(folder, f'20{i}_band', ring=ring, cap=.10)
    for i in range(2):
        sample(folder, f'20{3+i}_grip', ring=30, grip=True, lift=bool(i), cap=.10, gravity=True)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]), sys.argv[2])
