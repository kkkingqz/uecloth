"""Fixed V05 variants. Preserve every hem, waist and panel edge of the L pattern."""
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
SF = HERE.parents[1] / 'BakedWardrobe/SideFX'
sys.path.insert(0, str(SF / 'PatternShowcase'))


def prepare(root, source, mode, mm, loops):
    g = dict(np.load(source / 'W49.npz'))
    n = len(g['start'])
    band = g['panel'] == 'waistband'
    uv = g['uv'][band]
    ids = g['labels'][band]
    width = np.ptp(uv[:, 0])
    links = {}
    if mode == 'belt':
        # Independent double-sided contact strip outside the waistband. The guides
        # approximate loops with distance links, not actual sliding buckles.
        unique, inv = np.unique(ids, return_inverse=True)
        p = g['start'][unique].copy()
        direction = p[:, :2] - p[:, :2].mean(axis=0)
        direction /= np.linalg.norm(direction, axis=1, keepdims=True)
        p[:, :2] += .007 * direction
        p[:, 2] += (p[:, 2].mean() - p[:, 2]) * .15
        tri = g['tri'][band[g['tri']].all(axis=1)] - np.flatnonzero(band)[0]
        assert np.all(np.diff(np.flatnonzero(band)) == 1)
        f = n + inv[tri[:, ::-1]]
        assert np.array_equal(ids[tri[:, ::-1]], g['f'][band[g['tri']].all(axis=1)])
        coords = uv * np.array([mm / width, .8])
        edges = {}
        for t in tri:
            for a, b in zip(t, np.roll(t, -1)):
                key = tuple(sorted((n+inv[a], n+inv[b])))
                edges[key] = np.linalg.norm(coords[a] - coords[b]) * .001
        g['start'] = np.vstack((g['start'], p))
        g['edges'] = np.vstack((g['edges'], np.array(list(edges), dtype='i')))
        g['rest'] = np.r_[g['rest'], list(edges.values())]
        g['f'] = np.vstack((g['f'], f)).astype('i')
        g['mass'] = np.r_[g['mass'], np.full(len(unique), .040 / len(unique))]
        for x in np.arange(loops) * width / loops:
            for y in (6, 34):
                k = np.argmin(np.linalg.norm(uv - [x, y], axis=1))
                links[(ids[k], n+inv[k])] = .005
    elif mode in ('elastic', 'side'):
        # Stitched tape spans multiple original edges, without replacing their rest lengths.
        for k, (x, y) in enumerate(uv):
            if abs(y - 20) > 10:
                continue
            dx = (uv[:, 0] - x) % width
            j = np.argmin((dx-43)**2 + 2*(uv[:, 1]-y)**2)
            centre = (x + dx[j]*.5) % width
            if mode == 'side' and abs((centre % (width/2)) - width/4) > width/8:
                continue
            scale = mm/width if mode == 'elastic' else 2*mm/width - 1
            length = np.hypot(dx[j]*scale, uv[j, 1]-y)
            links[tuple(sorted((ids[k], ids[j])))] = length*.001
    else:
        raise ValueError(mode)
    assert links and min(links.values()) > 0
    np.savez(root/'W49.npz', **g)
    np.savez(root/'links.npz', pairs=np.asarray(list(links)), target=list(links.values()),
             elastic=mode == 'elastic')
    return dict(original=n, added=len(g['start'])-n, links=len(links), mode=mode,
                requested_mm=mm, guides=loops)


def hython():
    import coupled
    original = coupled.reinforce

    def auxiliary(data, cons, edges):
        original(data, cons, edges)
        extra = np.load('../../links.npz')
        attrs = [(a.name(), edges[0].attribValue(a)) for a in cons.primAttribs()]
        pts = cons.points()
        for (i, j), length in zip(extra['pairs'], extra['target']):
            edge = cons.createPolygon(is_closed=False)
            edge.addVertex(pts[int(i)])
            edge.addVertex(pts[int(j)])
            opened = np.linalg.norm(data['start'][j] - data['start'][i])
            for key, value in attrs:
                if key in ('restlength', 'trp_open'):
                    value = float(opened)
                if key in ('restlengthorig', 'trp_flat'):
                    value = float(length)
                if key == 'stiffness' and extra['elastic']:
                    value = 2500.
                edge.setAttribValue(key, value)
            edges.append(edge)
        np.save('tape.npy', np.r_[np.load('tape.npy'), extra['target']])

    coupled.reinforce = auxiliary
    trial = coupled.Coupled('W49', 0)
    if int(sys.argv[2]):
        trial.steps = min(int(sys.argv[2]), trial.steps)
    coupled.run('strong_dense', trial)
    np.save('acceleration.npy', trial.samples)


def measure(root, folder):
    from place import audit
    data = np.load(folder/'trajectory.npz')
    g = np.load(root/'W49.npz')
    r = np.load(root/'rig.npz')
    x, ids = data['x'], data['ids']
    cloth = x[:, len(data['mass']):]
    np.testing.assert_allclose(cloth[0], g['start'], atol=1e-7)
    targets = np.load(folder.parent/'targets.npz')
    p, index = targets['p'], targets['index']
    band = np.unique(g['labels'][g['panel']=='waistband'])
    z = cloth[:, band, 2]*1000
    hip = float(r['hips_z'])*10
    waist = float(r['waist_z'])*10
    heights = np.median(z, axis=1)
    os.chdir(root)
    rows = []
    for start in range(0, len(x), 16):
        sl = slice(start, min(start+16, len(x)))
        body = p[index[sl]].copy()
        delta = (x[sl, :len(ids)] - body[:, ids]) * 1000
        body[:, ids] = x[sl, :len(ids)]
        hits = audit(body*1000, r['faces'], cloth[sl]*1000, g['f'])
        a,b = g['edges'].T
        strain = np.linalg.norm(cloth[sl, a]-cloth[sl, b],axis=2)/g['rest']
        region = (body[:,ids,2]*1000 > hip) & (body[:,ids,2]*1000 < waist+40)
        for j, hit in enumerate(hits):
            i = start+j
            rows.append([i, heights[i], np.ptp(z[i]), *hit[:2], np.percentile(strain[j],99),
                         np.linalg.norm(delta[j,region[j]],axis=1).max(initial=0)])
    rows = np.array(rows)
    np.savetxt(folder/'belt.csv',rows,delimiter=',',comments='',
               header='frame,z_mm,span_mm,body_pairs,self_pairs,stretch99,regional_motion_mm')
    return dict(frames=len(x), above_rest_hips_120_mm=round(float(heights[min(120,len(x)-1)]-hip),2),
                end_above_rest_waist_mm=round(float(heights[-1]-waist),2),
                z_span_max_mm=round(float(rows[:,2].max()),2), body_hit_frames=int(sum(rows[:,3]>0)),
                self_hit_frames=int(sum(rows[:,4]>0)), peak_stretch99=round(float(rows[:,5].max()),3),
                regional_motion_max_mm=round(float(rows[:,6].max()),2))


def run_case(source, root, mode, mm, loops, block, steps):
    sys.path.insert(0, str(SF/'VellumCloth'))
    import run
    src = source / f'block{block}'
    directory = root / f'block{block}'
    directory.mkdir()
    for name in ['rig.npz', 'pairs.so', 'preset.json', 'surface.npz', 'Reserve.npz']:
        (root/name).symlink_to(source/name)
    for name in ['targets.npz','clips.json']:
        (directory/name).symlink_to(src/name)
    meta = prepare(root, source, mode, mm, loops)
    (root/'config.json').write_text(json.dumps(meta))
    os.chdir(directory)
    run.root = source/'launcher-16'
    run.run_job('W49', [HERE/'belt.py','hython',str(steps)], timeout=3600, allow_unattributed=True)
    return dict(**meta, **measure(root,directory/'W49'))


if __name__ == '__main__':
    if sys.argv[1]=='hython':
        hython()
    else:
        _,_,src,dest,mode,mm,loops,block,steps=sys.argv
        result=run_case(Path(src),Path(dest),mode,int(mm),int(loops),int(block),int(steps))
        (Path(dest)/'data.json').write_text(json.dumps(result,indent=2))
