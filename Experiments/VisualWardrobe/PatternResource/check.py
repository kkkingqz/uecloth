"""Cross-check the garment-only results against the separate UE1.3 records."""
import csv
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
import ctypes as ct
from fit_inputs import strain, limits, refine_contact, norm
from resource_pattern import CODES, BAKED, write
from display import interpolate


def atlas(g, src, out):
    uv = np.full_like(g['uv'], np.nan)
    with src.open() as file:
        rows = list(csv.DictReader(file))
    indices = g['face_uv'].ravel()
    assert len(rows) == len(indices)
    expected = np.array([[r[k] for k in ('x_mm','y_mm','u','v')] for r in rows], float)
    np.testing.assert_array_equal([int(r['point']) for r in rows], g['f'].ravel())
    np.testing.assert_array_equal([r['panel'] for r in rows], g['panel'][indices])
    np.testing.assert_allclose(expected[:, :2], g['uv'][indices], atol=6e-9, rtol=0)
    uv[indices] = expected[:, 2:]
    np.testing.assert_array_equal(uv[indices], expected[:, 2:])
    assert np.isfinite(uv).all() and uv.min() >= 0 and uv.max() <= 1
    fine = interpolate(uv, g['display_src'])
    def areas(q):
        return np.linalg.det(q[:,1:]-q[:,:1])
    old = areas(uv[g['face_uv']])
    new = areas(fine[g['display_faces']])
    assert (new > 0).all()
    np.testing.assert_allclose(new.reshape(-1,4), np.repeat(old[:,None]*.25,4,axis=1), atol=1e-14)
    np.savez_compressed(out/'atlas.npz', uv0=uv, display_uv0=fine)


def verify_mesh(g):
    f, sides = g['f'], g['rest_side_mm']
    pairs = np.sort(np.stack([f, np.roll(f,-1,1)], axis=2)).reshape(-1,2)
    edges, idx, count = np.unique(pairs, axis=0, return_counts=True, return_inverse=True)
    np.testing.assert_array_equal(edges, g['edges'])
    mean = np.bincount(idx.ravel(), sides.ravel())/count
    np.testing.assert_allclose(mean, g['rest']*1000, atol=1e-10)
    # Each sewing segment is shared by two faces, each free hem by one.
    sewn = g['labels'][g['seam_pairs'][:,1:3]]
    np.testing.assert_array_equal(sewn, g['labels'][g['seam_pairs'][:,3:5]])
    sewn_ids = {tuple(sorted(x)) for x in sewn}
    assert len(sewn_ids) == len(sewn)
    assert sewn_ids <= set(map(tuple, edges[count == 2]))
    # Independent directional tests: rotate coordinates into the face's grain frame.
    raw = g['uv'][g['face_uv']]
    aligned = (raw[:,1:]-raw[:,:1]) @ g['direction_xy'][:,:2].transpose(0,2,1)
    for warp, weft in [(1.,1.), (1.2,1.), (1.,1.2)]:
        bias = np.hypot(warp,weft)/np.sqrt(2)
        result = norm(g['direction_coeff'] @ (aligned*[warp,weft]))
        np.testing.assert_allclose(result, np.tile([warp,weft,bias,bias],(len(f),1)), atol=1e-10)
    return int((count==1).sum())


def distances(lib, faces, skin, xyz):
    tri = np.ascontiguousarray(faces,'i')
    x = np.ascontiguousarray(skin,'d')
    y = np.ascontiguousarray(xyz,'d')
    assert x.shape == (68558,3) and tri.shape == (137100,3)
    assert tri.min() >= 0 and tri.max() < len(x)
    gap = np.empty(len(y),float)
    ptr = lambda a: ct.c_void_p(a.ctypes.data)
    lib.distances(len(y),ptr(y),len(tri),ptr(tri),ptr(x),ptr(gap))
    return gap*1000


def classes(held, w):
    return np.where(held, 0, np.where(w < 1, 1, 2))


def read_support(path, n):
    with path.open('rb') as f:
        magic, size, _, _ = np.fromfile(f, '<i4', 4)
        assert magic == 0x314B5357 and n == size
        held = np.fromfile(f, 'u1', n).astype(bool)
        weights = np.fromfile(f, '<f4', n)
    assert len(weights)==n
    return held, weights


def capture(g, info, body, matrix, files, lib, proximity):
    code = info['code']
    base = matrix/body
    old = base/(code+'.npz')
    files.add(old)
    with np.load(old) as ref:
        assert set(ref.files)-set(g) == {'start'}
        for key in ref.files:
            if key!='start':
                np.testing.assert_array_equal(g[key],ref[key])
    clips = base/'block0/clips.json'
    files.add(clips)
    index = json.loads(clips.read_text())['stand'][0]
    raw = np.load(base/'block0'/code/'cloth.npy', mmap_mode='r')[index]
    xyz = raw.astype(float)*1000
    assert xyz.shape==(len(g['mass']),3) and np.isfinite(xyz).all()
    f = g['f']
    y = xyz[f]
    virtual = interpolate(xyz, g['display_sim'])
    v = virtual[g['display_faces']].reshape(len(f),4,3,3)
    np.testing.assert_array_equal(v[:,range(3),range(3)], y)
    mid_error = norm(v[:,3]-.5*(y+np.roll(y,-1,1))).max()
    assert mid_error < 1e-10
    ratio = strain(g, xyz)
    assert np.isfinite(ratio).all()
    area = g['area_mm2']
    high = ratio > limits(g, info, working=True)
    stats = dict(body=body,code=code,stand_frame=index,mid_error_mm=mid_error,
                 over_work_area_pct=round(100*area[high.any(1)].sum()/area.sum(),3))
    for k,name in enumerate(('warp','weft','bias_plus','bias_minus')):
        stats[name+'_p95_ratio'] = round(np.percentile(ratio[:,k],95),5)
        stats[name+'_max_ratio'] = round(ratio[:,k].max(),5)
    stats['stand_xyz_sha256']=hashlib.sha256(raw.tobytes()).hexdigest()
    skin = np.load(base/'block0'/code/'body.npy',mmap_mode='r')[index]
    stats['stand_skin_sha256'] = hashlib.sha256(skin.tobytes()).hexdigest()
    files.add(base/'rig.npz')
    with np.load(base/'rig.npz') as rig:
        single = distances(lib,rig['faces'],skin,raw)
    room = matrix/'Room'/body/code
    prior = room/'support.bin'
    gap_path = matrix/'UE'/body/(code+'_median.npy')
    if body=='S':
        gap_path = gap_path.parent/'contact'/gap_path.name
    rule = BAKED/'UEPlayback/Matrix/zones.json'
    files.add(rule)
    override = json.loads(rule.read_text()).get(body,{}).get(code,{})
    gap = None
    if gap_path.exists():
        files.add(gap_path)
        gap = np.load(gap_path)
        assert gap.shape==(len(xyz),) and np.isfinite(gap).all()
    designed = classes(g['design_hold'],g['design_free'])
    row = dict(body=body,code=code,override=int(bool(override)),gap=int(gap is not None))
    controls = dict(body=body,code=code,points=len(xyz),
                    near5=int((single<=5).sum()),median_mm=round(np.median(single),3))
    for label, group in info['supports'].items():
        proximity.append(dict(body=body,code=code,support=label,points=len(group),
                              near5=int((single[group]<=5).sum()),median_mm=round(np.median(single[group]),3)))
    if (room/'fit.txt').exists():
        files.add(room/'fit.txt')
        assert not prior.exists() and (body,code)==('B','W49')
        row.update(status='lost_support',held='',blend='',free='',changed='',mismatch='',support_free='')
    else:
        applied = {**info['design'], **override}
        held,w = refine_contact(g,applied,gap)
        if prior.exists():
            files.add(prior)
            h0,w0 = read_support(prior,len(xyz))
            np.testing.assert_array_equal(held,h0)
            np.testing.assert_array_equal(w,w0)
        else:
            assert not override and 'release_mm' not in info['design'] and held.all()
            h0,w0 = np.ones(len(xyz),bool),np.zeros(len(xyz))
        actual = classes(h0,w0)
        for key,policy in [('stand',info['design']),('common',info['contact_candidate'])]:
            trial = classes(*refine_contact(g,policy,single))
            controls[key+'_free'] = int((trial==2).sum())
            controls[key+'_changed'] = int((trial!=actual).sum())
            controls[key+'_false_free'] = int(((trial==2)&(actual==0)).sum())
            controls[key+'_false_held'] = int(((trial==0)&(actual==2)).sum())
        counts = np.bincount(actual,minlength=3)
        row.update(status='stream' if prior.exists() else 'baked',held=counts[0],blend=counts[1],
                   free=counts[2],changed=int((designed!=actual).sum()),
                   mismatch=int((classes(held,w)!=actual).sum()),
                   support_free=int((actual[g['support_distance_mm']==0]==2).sum()))
    return {**row, **controls},stats


def run(folder, matrix, kit, library):
    lib = ct.CDLL(str(library.resolve()))
    lib.distances.restype = None
    proximity = []
    inventory, regions, strain, materials, anchors = [], [], [], [], []
    files = set()
    for code in CODES:
        dest = folder/code
        with np.load(dest/'pattern.npz') as src:
            g = dict(src)
        info = json.loads((dest/'pattern.json').read_text())
        count = verify_mesh(g)
        try:
            limits(g,info)
        except ValueError as e:
            assert str(e)=='unknown hard limit'
        else:
            raise AssertionError('undocumented maximum')
        example = {k:dict(warp=1.02,weft=1.02,bias=1.02) for k in info['materials']}
        assert (limits(g,dict(info,hard_max_ratio=example))==1.02).all()
        sample = {k:dict(warp=1.1,weft=1.2,bias=1.3) for k in info['materials']}
        assert (limits(g,dict(info,hard_max_ratio=sample))==[1.1,1.2,1.3,1.3]).all()
        # Fixed panel-to-simulation indices must agree at both ends of every seam.
        np.testing.assert_array_equal(g['display_sim'],g['labels'][g['display_src']])
        np.testing.assert_array_equal(g['display_sim'][:len(g['uv']),0],g['labels'])
        expected = kit/'UV'/code/'corners.csv'
        files.add(expected)
        atlas(g,expected,dest)
        z = classes(g['design_hold'],g['design_free'])
        counts = np.bincount(z,minlength=3)
        inventory.append(dict(code=code,panels=len(info['pattern']['pieces']),seams=len(info['pattern']['seams']),
                              pairs=len(g['seam_pairs']),open_segments=count,points=len(z),faces=len(g['f']),
                              panel_points=len(g['uv']),display_points=len(g['display_src']),
                              display_faces=len(g['display_faces']),mass_g=round(1000*g['mass'].sum(),4),
                              design_held=counts[0],design_blend=counts[1],design_free=counts[2],
                              bytes=sum(p.stat().st_size for p in dest.iterdir())))
        for k,ids in info['supports'].items():
            anchors.append(dict(code=code,support=k,points=len(ids),held=int((z[ids]==0).sum())))
        for panel,p in info['pattern']['pieces'].items():
            mask = g['panel'][g['face_uv'][:,0]]==panel
            ix = np.flatnonzero(mask)[0]
            w = g['work_ratio'][ix]
            materials.append(dict(code=code,panel=panel,fabric=p['fabric'],layers=p['layers'],
                                  grain_x=p['grain'][0],grain_y=p['grain'][1],warp=w[0],weft=w[1],
                                  bias=w[2],hard_limit='unknown'))
        for body in 'SBT':
            row, stats = capture(g,info,body,matrix,files,lib,proximity)
            regions.append(row)
            strain.append(stats)
    for label,rows in [('garments',inventory),('zones',regions),('stand',strain),
                       ('proximity',proximity),('materials',materials),('supports',anchors)]:
        write(folder/(label+'.csv'),rows)
    (folder/'sources.txt').write_text(''.join(str(p)+'\n' for p in sorted(files)))


if __name__ == '__main__':
    run(*map(Path,sys.argv[1:]))
