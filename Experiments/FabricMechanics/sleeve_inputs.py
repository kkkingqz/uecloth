"""Read-only preflight of the left sleeve panels used by GarmentMotion/prepare.py."""
import csv
import sys
from pathlib import Path

import numpy as np

from samples import strain


def inspect(file):
    with np.load(file) as g:
        # Same panel split as prepare.strips. The preceding two panels form the torso.
        a, b = np.cumsum(g['parts'][:, 1])[1:3]
        tri = g['tri'][a:b]
        uv = g['uv'][g['panels']][a:b]
        x = g['x']
        shared = np.intersect1d(tri, g['tri'][:a])
        edge = np.linalg.norm(uv-np.roll(uv, 1, axis=1), axis=2)
        edge3 = np.linalg.norm(x[tri]-np.roll(x[tri], 1, axis=1), axis=2)
        attached = np.isin(tri, shared)
        fixed = attached & np.roll(attached, 1, axis=1)
        pitch = edge.min(axis=1)*10
        peak = strain(x, tri, uv)[0]
        area = np.abs(np.linalg.det(uv[:, 1:]-uv[:, :1]))
        return dict(size=file.stem, nodes=np.unique(tri).size, triangles=len(tri),
                    pitch_min_mm=pitch.min(), pitch_median_mm=np.median(pitch),
                    suggested_sub=int(np.ceil(60/pitch.min())), peak_pct=(peak.max()-1)*100,
                    over10_area_pct=100*area[peak > 1.1].sum()/area.sum(),
                    shared_nodes=len(shared), actual_pins=np.intersect1d(tri, g['pins']).size,
                    seam_edge_max_pct=100*((edge3/edge)[fixed].max()-1),
                    seam_edges_over10=((edge3/edge)[fixed] > 1.1).sum())


def prepare(folder, sources, series='sleeve'):
    import json
    import struct
    from samples import check_grip
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'GarmentMotion'))
    from prepare import unit, rotation

    loose, _, avatar = map(Path, sources.read_text().splitlines())
    g = np.load(loose/'34.npz')
    sk = np.load(loose/'skeleton.npz')
    a, b = np.cumsum(g['parts'][:, 1])[1:3]
    sleeve = g['tri'][a:b]
    ids, tri = np.unique(sleeve, return_inverse=True)
    tri = tri.reshape(-1, 3)[:, ::-1]
    uv = g['uv'][g['panels']][a:b, ::-1]
    x = g['x'][ids]
    pin = np.isin(ids, g['tri'][:a])
    limits = np.where(pin, 0., 150.)
    weights = np.zeros(len(x))
    drive = np.zeros((360, 2))
    check_grip(x, tri, uv, limits, weights, drive, .1)
    sub = inspect(loose/'34.npz')['suggested_sub']

    body = sk['body']
    inside = ((body >= x.min(axis=0)-2) & (body <= x.max(axis=0)+2)).all(axis=1)
    selected = inside[sk['faces']].any(axis=1)
    nodes, faces = np.unique(sk['faces'][selected], return_inverse=True)
    faces = faces.reshape(-1, 3)[:, ::-1]
    assert len(nodes) <= 1024 and len(faces) <= 2048
    labels = sk['labels'].tolist()
    upper, lower, hand = [labels.index(k) for k in ('upperarm01.L','lowerarm01.L','wrist.L')]
    shoulder, pivot, wrist = sk['heads'][[upper, lower, hand]]
    axis = unit(np.cross(pivot-shoulder, wrist-pivot))
    parents = np.load(avatar/'topology.npz')['parents']
    desc = np.zeros(len(labels), bool)
    for i, parent in enumerate(parents):
        desc[i] = i == lower or (parent >= 0 and desc[parent])
    assert desc[hand] and not desc[upper]
    mix = (desc[sk['bi']] * sk['bw']).sum(axis=1)
    t = np.arange(1, 361)
    u = np.clip(np.minimum((t-60)/75, (240-t)/75), 0., 1.)
    angles = 55*u*u*(3-2*u)
    rotations = np.array([rotation(axis, np.deg2rad(v)) for v in angles])
    delta = (body[nodes]-pivot) @ (rotations-np.eye(3)).transpose(0,2,1)
    track = body[nodes] + mix[nodes, None]*delta
    edges = np.sort(np.concatenate([tri[:, [i, i-1]] for i in range(3)]), axis=1)
    unique, counts = np.unique(edges, axis=0, return_counts=True)
    rim = np.unique(unique[counts==1])
    cuff = rim[~pin[rim]]
    assert pin.sum()==24 and len(cuff)>8
    np.savez(folder/'sleeve.npz', body=body, faces=sk['faces'], nodes=nodes, selected=selected,
             rotations=rotations, mix=mix, wrist=wrist, pivot=pivot, cuff=cuff, angles=angles)
    (folder/'source.txt').write_text(str(sources.resolve()))
    trials = [('Teagan34_'+mode, probe, 0, None) for mode, probe in
              [('stock', 1), ('reverse', 3), ('end', 5)]]
    if series == 'fold':
        for group, mask in [('edge',1), ('axial',2), ('springs',3), ('bend',4),
                            ('contact',8), ('elastic',7)]:
            trials.append(('omit_'+group, 1, mask, None))
    if series in ('placement','relaxed'):
        import subprocess
        np.savez(folder/'rest.npz', x=x, tri=tri, uv=uv, pin=pin)
        script = Path(__file__).resolve().with_name('unfold.py')
        subprocess.run(['flatpak','run','org.blender.Blender','-b','--factory-startup',
                        '-t','3','--python-exit-code','1','-P',str(script),'--',
                        str(folder.resolve()),series if series=='placement' else 'planes'], check=True)
        if series == 'relaxed':
            from relax_start import relax
            starts = {'relaxed':relax(folder)}
        else:
            starts = dict(np.load(folder/'starts.npz'))
        trials = [(shape+'_'+mode, probe, 0, start) for shape, start in starts.items()
                  for mode, probe in [('stock',1),('end',5)]]
        assert len(trials) == (4 if series=='placement' else 2)
    if series in ('neighbors','refresh'):
        trials = []
        variants = [('native',0)] if series=='neighbors' else [('repeat',1),('updated',2)]
        for rings in (5,2,1):
            for variant, refresh in variants:
                name = f'N{rings}_{variant}_stock'
                (folder/(name+'.sample.timing')).write_bytes(struct.pack('<ii',rings,refresh))
                trials.append((name,1,0,None))
    for name, probe, mask, start in trials:
        if series != 'sleeve':
            with (folder/(name+'.sample.fold')).open('xb') as side:
                side.write(struct.pack('<i',mask))
                if start is not None:
                    assert np.array_equal(start[pin],x[pin]) and np.isfinite(start).all()
                    np.asarray(start, dtype='<f4').tofile(side)
        cfg = dict(name=name, sub=sub, iterations=4, passes=0, probe=probe, cap=.1, track=True)
        (folder/(name+'.json')).write_text(json.dumps(cfg, indent=2))
        with (folder/(name+'.sample')).open('xb') as f:
            f.write(struct.pack('<9i6f',len(x),len(tri),len(nodes),len(faces),360,sub,4,0,3,
                                -981,.1,100,100,40,.25))
            for v in [x, tri, uv, limits, weights, body[nodes], faces, drive]:
                np.asarray(v, dtype='<u4' if v is tri or v is faces else '<f4').tofile(f)
            f.write(struct.pack('<i',probe))
            np.asarray(track, dtype='<f4').tofile(f)
    print('sleeve, seam, cuff, skin, faces, substeps', len(x), pin.sum(), len(cuff), len(nodes), len(faces), sub)


if __name__ == '__main__':
    loose, tight, _ = map(Path, Path(sys.argv[1]).read_text().splitlines())
    rows = [inspect((tight if size == 30 else loose)/f'{size}.npz') for size in (30, 32, 34)]
    w = csv.DictWriter(sys.stdout, rows[0], lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
