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


def grid(nx, ny, width, length, perimeter=0, offset=0, diagonal="slash"):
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
            flip = (diagonal == 'back' or (diagonal == 'check' and (x+y)%2 == 1)
                    or (diagonal == 'other' and (x+y)%2 == 0))
            pair = [[0, 1, 3], [0, 3, 2]] if flip else [[0, 1, 2], [2, 1, 3]]
            for f in pair:
                faces.append(ids[y:y+2, x:x+2].ravel()[f])
                corners.append(uv[y:y+2, x:x+2].reshape(4, 2)[f])
    return xyz.reshape(-1, 3), np.array(faces), np.array(corners)


def check_grip(x, tri, uv, limits, weights, drive, cap):
    # Length is convex in the scalar displacement: its maximum lies at an endpoint.
    for k in range(3):
        i, j = tri[:, k], tri[:, (k+1) % 3]
        pinned = (limits[i] == 0) & (limits[j] == 0)
        length = np.linalg.norm(uv[:, k] - uv[:, (k+1) % 3], axis=1)
        for h in [0, drive[:, 1].min(), drive[:, 1].max()]:
            delta = x[i]-x[j]
            delta[:, 2] += h*(weights[i]-weights[j])
            if (pinned & (np.linalg.norm(delta, axis=1) > length*(1+cap))).any():
                raise ValueError('fixed edge cannot satisfy the pattern limit')


def sample(folder, name, *, cap=.02, force=.32, angle=0, multiplier=1, warp=100, seam=False,
           fine=False, ramp=45, sub=2, iterations=4, bend=.25, gravity=False, lift=False,
           cantilever=False, conflict=False, ring=0, grip=False, passes=0, probe=0, allowance=3.2,
           reproduce_invalid_grip=False, cells=None, turn=None, metric=None, clock=None,
           weft=100, bias=40, layout=None):
    config = {k: v for k, v in locals().items() if k != 'folder'}
    del config['reproduce_invalid_grip']
    if layout is None:
        del config['layout']
    if weft == 100 and bias == 40:
        del config['weft'], config['bias']
    steps, repeats = 360, 3
    if clock is None:
        del config['clock']
    else:
        steps, repeats = 6*clock['hz'], clock['repeats']
    if metric is None:
        del config['metric']
    if cells is None:
        del config['cells']
    if turn is None:
        del config['turn']
    if not probe:
        del config['probe'], config['allowance']
    nx, ny = (32, 6) if ring else (8, 32) if fine else (4, 16)
    square = probe in (6,7) or (layout and layout.get('fixture')=='biax')
    if cells is not None:
        assert not ring and not fine
        nx, ny = cells, cells if square else 4*cells
    columns = nx if ring else nx+1
    if ring:
        x, tri, uv = grid(nx, ny, 30, 6, ring + allowance)
        body, faces, _ = grid(nx, 30, ring, 30, ring, 12)
    else:
        width, length = (12, 12) if square else (6, 24)
        x, tri, uv = grid(nx, ny, width, length, diagonal=layout['diagonal'] if layout else 'slash')
        if layout and layout.get('reverse'):
            tri, uv = tri[::-1].copy(), uv[::-1].copy()
        body, faces = [], []
    if cells is not None:
        # Keep the plane and its 10 mm grid off spatial hash boundaries.
        config['translation_cm'] = [.171875, .3125, .21875]
        if clock and clock.get('control') in ('center', 'center_stiff'):
            config['translation_cm'][2] += 12
        x += config['translation_cm']
    if sub == 'auto':
        # Shortest pattern edge in the regular right-triangle grids, in cm.
        h = np.linalg.norm(uv - np.roll(uv, 1, axis=1), axis=2).min()
        sub = int(np.ceil(np.round(6/h, 10)))
        assert 2 <= sub <= 8
        config.update(sub=sub, automatic=True, pitch_mm=10*h)
    if cantilever:
        x[:, 1], x[:, 2] = -x[:, 2], 0
    if layout and 'join' in layout:
        from seam_inputs import chart
        chart(folder,name,layout,uv,nx)
    if seam:
        uv[uv[:, :, 1].mean(axis=1) > 12] += [9, -12]
    a = np.radians(angle)
    uv = uv @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    limits = np.full(len(x), 150.)
    weights = np.zeros(len(x))
    if not ring or grip:
        limits[:columns*(2 if cantilever else 1)] = 0
    phase = np.arange(360) % 180 + 1
    if clock:
        # Sample the same force envelope at native or shared 30 Hz, then hold it.
        hz, rate = clock['hz'], clock['drive_hz']
        assert hz % rate == 0 and cells and not turn
        phase = (np.arange(steps)//(hz//rate) % (3*rate) + 1)*(60/rate)
    envelope = np.clip(np.minimum(phase/ramp, (120-phase)/45), 0, 1)
    if clock and 'profile' in clock:
        # Hold the ramp midpoints fixed, preserving the integrated impulse.
        assert ramp in (9, 45) and angle in (0, 90)
        offset = (45-ramp)//2
        envelope = np.clip((np.minimum(phase, 120-phase)-offset)/ramp, 0, 1)
        if clock.get('recovery'):
            envelope[steps//2:] = 0
    drive = np.zeros((steps, 2))
    if turn:
        assert grip and gravity and not lift and turn in ('smooth', 'sharp')
        weights[:columns] = 1
        for t0, t1, start, end in [(20, 45, 0, 5), (45, 95, 5, -5), (95, 120, -5, 0)]:
            mask = (phase > t0) & (phase <= t1)
            t = (phase[mask]-t0)/(t1-t0)
            if turn == 'smooth':
                t = t*t*(3-2*t)
            drive[mask, 1] = start+(end-start)*t
    elif conflict:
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
    if layout and 'fixture' in layout:
        from bending_inputs import configure
        configure(folder, name, layout, x, limits, weights, drive, columns, envelope)
    if metric is not None:
        from rest_inputs import place
        x = place(folder, name, x, limits, metric)
    if probe and not reproduce_invalid_grip:
        check_grip(x, tri, uv, limits, weights, drive, cap)
    file = folder / (name+'.sample')
    with file.open('xb') as stream:
        stream.write(struct.pack('<9i6f', len(x), len(tri), len(body), len(faces), steps, sub,
                                 iterations, passes, repeats, -981 if gravity else 0, cap,
                                 warp*multiplier, weft*multiplier, bias*multiplier, bend))
        for array in [x, tri, uv, limits, weights, body, faces, drive]:
            np.asarray(array, dtype='<u4' if array is tri or array is faces else '<f4').tofile(stream)
        if probe:
            stream.write(struct.pack('<i', probe))
    file.with_suffix('.json').write_text(json.dumps(dict(config, columns=columns), indent=2))


def prepare(folder, series):
    check()
    if series == 'seams':
        from seam_inputs import prepare as seams
        seams(folder, sample)
        return
    if series == 'limit':
        from limit_inputs import prepare as limits
        limits(folder, sample)
        return
    if series == 'bending':
        from bending_inputs import prepare as bending
        bending(folder, sample)
        return
    if series == 'shear':
        from shear_inputs import prepare as shear
        shear(folder, sample)
        return
    if series == 'tensile':
        from tensile_inputs import prepare as tensile
        tensile(folder, sample)
        return
    if series == 'convergence':
        from convergence_inputs import prepare as convergence
        convergence(folder, sample)
        return
    if series == 'rest':
        from rest_inputs import prepare as rest
        rest(folder, sample)
        return
    if series == 'audit':
        cases = dict(zero=dict(force=0), base={}, limit10=dict(cap=.10),
                     stiff=dict(multiplier=4), warp=dict(warp=400),
                     sub4=dict(sub=4), sub8=dict(sub=8), iter8=dict(iterations=8),
                     distributed2=dict(probe=1), distributed4=dict(probe=1,sub=4),
                     seam=dict(seam=True), weight=dict(gravity=True),
                     project=dict(passes=12),
                     cuff=dict(ring=30,allowance=2.6,cap=.10,probe=5,sub=4))
        for name, options in cases.items():
            sample(folder,name,**{'force':.004,**options})
        return
    if series in ('sleeve','fold','placement','relaxed','neighbors','refresh'):
        from sleeve_inputs import prepare as sleeve
        sleeve(folder, Path('Artifacts/GarmentMotion/2026-12-15_19-37-06-333654Z_Anny_A_sleeve_length_pose_cache/sources.txt'), series)
        return
    if series == 'schedule':
        for n in (4, 6):
            sample(folder, f'weight_{n}_double_end', cells=n, force=.004,
                   gravity=True, sub=2*n, probe=5)
        for mm in (326, 329, 332):
            sample(folder, f'free_{mm}_auto_end', ring=30, allowance=(mm-300)/10,
                   cap=.1, sub='auto', probe=5)
        for turn in (None, 'smooth', 'sharp'):
            label = turn or 'still'
            sample(folder, f'{label}_326_auto_end', ring=30, allowance=2.6,
                   cap=.1, grip=True, gravity=True, turn=turn, sub='auto', probe=5)
        return
    if series == 'weight':
        for mode, probe in [('stock', 1), ('reverse', 3)]:
            for n in (4, 6, 8):
                sample(folder, f'weight_{n}_double_{mode}', cells=n, force=.004,
                       gravity=True, sub=2*n, probe=probe)
        return
    if series in ('mesh', 'reversal'):
        for mode, probe in [('stock', 1), ('reverse', 3)]:
            if series == 'mesh':
                for n in range(4, 9):
                    for sub in (['auto', 4] if n in (6, 8) else ['auto']):
                        for load in ('pull', 'weight'):
                            sample(folder, f'{load}_{n}_{sub}_{mode}', cells=n, force=.004,
                                   gravity=load == 'weight', sub=sub, probe=probe)
            else:
                for mm in (326, 329, 332):
                    for sub in (2, 'auto'):
                        sample(folder, f'free_{mm}_{sub}_{mode}', ring=30, allowance=(mm-300)/10,
                               cap=.1, sub=sub, probe=probe)
                for mm, sub in [(326, 2), (326, 'auto'), (329, 'auto')]:
                    for turn in (None, 'smooth', 'sharp'):
                        label = turn or 'still'
                        sample(folder, f'{label}_{mm}_{sub}_{mode}', ring=30, allowance=(mm-300)/10,
                               cap=.1, grip=True, gravity=True, turn=turn, sub=sub, probe=probe)
        return
    if series == 'direction':
        try:
            sample(folder, 'impossible', ring=30, cap=.1, grip=True, gravity=True, probe=4)
        except ValueError as err:
            if str(err) != 'fixed edge cannot satisfy the pattern limit':
                raise
            print('expected rejection', err)
        else:
            raise AssertionError('accepted incompatible pinned edge')
        for mode, probe in [('reverse', 3), ('guard', 4)]:
            sample(folder, f'pull_0_2_{mode}', force=.004, probe=probe)
            for mm in (280, 300, 305, 330, 345):
                sample(folder, f'band_{mm}_{mode}', ring=mm/10, cap=.1, probe=probe)
            sample(folder, f'start326_{mode}', ring=30, cap=.1, allowance=2.6, probe=probe)
            for lift in (False, True):
                sample(folder, f'held326_{int(lift)}_{mode}', ring=30, cap=.1, grip=True,
                       lift=lift, gravity=True, allowance=2.6, probe=probe)
        return
    if series in ('substep', 'grip'):
        def compare(label, modes=('stock', 'post', 'joint'), **kw):
            for mode in modes:
                sample(folder, f'{label}_{mode}', probe=2 if mode == 'joint' else 1,
                       passes=12 if mode == 'post' else 0, **kw)
        if series == 'grip':
            compare('start326', ring=30, cap=.1, allowance=2.6)
            for lift in (False, True):
                compare(f'held326_{int(lift)}', ring=30, cap=.1, grip=True, lift=lift,
                        gravity=True, allowance=2.6)
            return
        for fine in (False, True):
            for sub in (2, 4, 8):
                compare(f'pull_{int(fine)}_{sub}', fine=fine, sub=sub, force=.004)
        for sub in (2, 8):
            compare(f'weight_{sub}', sub=sub, gravity=True)
        compare('idle', ('joint',), force=0)
        compare('conflict', ('stock', 'joint'), conflict=True, cap=.1)
        for mm in (280, 300, 305, 330, 345):
            compare(f'band_{mm}', ring=mm/10, cap=.1)
        for lift in (False, True):
            # Deliberate negative control from the first substep run.
            compare(f'grip_{int(lift)}', ring=30, cap=.1, grip=True, lift=lift, gravity=True,
                    reproduce_invalid_grip=True)
        return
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
