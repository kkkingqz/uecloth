"""Build reproducible neutral cases and optionally re-read the archived UE substeps."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

import cloth_exchange as ex
from samples import prepare


ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT/'Docs/Reports/FabricMechanics'
ARCHIVES = {
    'rest':'2026-12-16_17-49-53Z_Fabric01_1_PatternRest_Strip_Cuff',
    'limit':'2026-12-16_19-03-09Z_Fabric01_6_Nonlinear_StrainLimit',
    'seams':'2026-12-16_19-25-52Z_Fabric01_7_WeldedSeams_TwoPanels',
}
# Identical mechanical input for stock and barrier. No solver-specific recipe
# in the scene identity. Only the result records the constraint algorithm.
SAMPLES = {
    'rest': ['flat','stretch_2d','stretch_transfer'],
    'limit': [
        'pull_+00_04mN_15mm_s04_+0.00_normal_cap10',
        'pull_+90_04mN_15mm_s04_+0.00_normal_cap10',
        'pull_+00_16mN_15mm_s04_+0.00_normal_cap10',
        'pull_+90_16mN_15mm_s04_+0.00_normal_cap10',
        'pull_+90_16mN_15mm_s04_+0.00_normal_cap10_fast',
        'pull_+90_16mN_10mm_s06_+0.00_normal_cap10',
        'slide_+00_04mN_15mm_s04_+0.00_normal_cap10',
        'slide_+00_16mN_15mm_s04_+0.00_normal_cap10',
        'slide_-45_04mN_15mm_s04_+0.05_normal_cap10',
        'crush_+00_00mN_10mm_s06_+0.05_normal_cap10',
    ],
    'seams': [
        'across_AA_00mN_15mm_s04_width54',
        'across_AA_00mN_15mm_s04_width66',
        'across_AA_16mN_15mm_s04',
        'across_AB_16mN_15mm_s04_w50',
        'across_AB_16mN_15mm_s04_w50_two',
        'along_AB_16mN_15mm_s04_w50_two',
        'along_AA_16mN_15mm_s04_right',
        'along_AB_16mN_15mm_s04_w50_left',
        'along_AB_16mN_15mm_s04_w50_right',
        'along_AB_16mN_15mm_s04_fast_w50_right',
    ],
}


def space(x):
    return x.astype(float)*[.01,-.01,.01]


def charts(tri, corners, layout, columns):
    # Index by panel and spatial node, never by distance in a texture atlas.
    join = layout.get('join','plain')
    panel = np.zeros(len(tri),'<i4')
    if join!='plain':
        coords = tri%columns if join=='along' else tri//columns
        panel[:] = coords.mean(axis=1)>coords.max()/2
    ids = {}
    uv, nodes = [], []
    uv_tri = np.empty_like(tri)
    for j,(part,face) in enumerate(zip(panel,tri)):
        for i,node in enumerate(face):
            key = (part,node)
            if key not in ids:
                ids[key] = len(uv)
                uv.append(corners[j,i])
                nodes.append(node)
            uv_tri[j,i] = ids[key]
    uv = np.array(uv)
    np.testing.assert_array_equal(uv[uv_tri],corners)
    pairs = [(ids[0,k],ids[1,k]) for k in sorted(set(nodes)) if (0,k) in ids and (1,k) in ids]
    return dict(panel=panel,uv_m=uv,uv_node=np.array(nodes,'<i4'),uv_tri=uv_tri,
                seam_pairs=np.array(pairs,'<i4').reshape(-1,2))


def make_scene(folder, name, source):
    file = folder/(source+'.sample')
    cfg = json.loads(file.with_suffix('.json').read_text())
    lay = cfg.get('layout',{})
    fixture = lay.get('fixture','rest')
    with file.open('rb') as stream:
        n,t,b,m,frames,sub,it,passes,_ = map(int,np.fromfile(stream,'<i4',9))
        gravity,cap,*_ = np.fromfile(stream,'<f4',6)
        ex.require(not (b or m or passes or gravity) and cfg['probe'] in (1,6)
                   and not cfg.get('metric',{}).get('rest3d'), 'unsupported UE input')
        build = space(np.fromfile(stream,'<f4',3*n).reshape(n,3))
        tri = np.fromfile(stream,'<i4',3*t).reshape(t,3)
        corners = np.fromfile(stream,'<f4',6*t).reshape(t,3,2).astype(float)*.01
        limit,weights = np.fromfile(stream,'<f4',2*n).reshape(2,n).astype(float)
        drive = np.fromfile(stream,'<f4',2*frames).reshape(frames,2).astype(float)
        ex.require(np.fromfile(stream,'<i4').tolist()==[cfg['probe']], 'probe')
    start = build.copy()
    fold = Path(str(file)+'.fold')
    if fold.is_file() and fold.stat().st_size>4:
        start = space(np.fromfile(fold,'<f4',offset=4).reshape(n,3))
    cols = cfg['columns']
    charts2d = charts(tri,corners,lay,cols)
    # Chaos rescales total mass by pattern area, then distributes in build space.
    q = build[tri]
    areas = np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)/2
    pattern_area = np.linalg.det(corners[:,1:]-corners[:,:1]).sum()/2
    mass = np.bincount(tri.ravel(),weights=np.repeat(areas/areas.sum()*.17*pattern_area/3,3))
    pins = np.flatnonzero(limit==0).astype('<i4')
    targets = np.repeat(start[None,pins],frames+1,axis=0)
    targets[1:,:,2] += drive[:,1,None]*weights[pins]*.01
    direction = [1,0,0] if fixture=='slide' else [0,0,-1]
    if not drive[:,0].any():
        weights[:] = 0
    probe = np.arange(n-cols,n,dtype='<i4')
    mix = np.zeros(n)
    if lay.get('mapped'):
        mix = np.fromfile(str(file)+'.mix','<f4').astype(float)
    caps = np.full(t,cfg['cap'])
    if lay.get('separate'):
        caps = np.fromfile(str(file)+'.caps','<f4').astype(float).round(7)
    np.testing.assert_allclose(cap,cfg['cap'])
    panels = list(lay.get('panels','B' if fixture=='rest' else 'A'))
    if panels==['B']:
        mix[:] = 1
    meta = dict(version=ex.VERSION,kind='scene',space=ex.SPACE,units=ex.UNITS,name=name,
                fixture=fixture,hz=60,substeps=sub,panels=panels,material_axes=['weft','warp'],
                density_kg_m2=.17,abs_green_limits=None,
                contact=dict(self_margin_m=.002,friction=.3,body_margin_m=.002),
                chaos=dict(iterations=it,bend=cfg['bend'],damping=.1,
                           spring_weft_warp_bias=dict(A=[1.25,100,.5],B=[100,100,40])))
    arrays = dict(**charts2d,tri=tri,build_m=build,start_m=start,velocity_m_s=np.zeros_like(start),
                  mass_kg=mass,cap=caps,mix_b=mix,pins=pins,pin_target_m=targets,
                  rail=probe if fixture=='slide' else np.empty(0,'<i4'),probe=probe,
                  time_s=np.arange(frames+1)/60,load_weights=weights,force_N=drive[:,0,None]*direction,
                  gravity_m_s2=np.zeros((frames,3)),body_tri=np.empty((0,3),'<i4'),
                  body_m=np.empty((frames+1,0,3)))
    return meta,arrays


def archive_run(folder, src, case, row, scene, dest, hashes):
    m,a = scene
    name = row['case']
    stem = name+'.sample'
    def checked(filename):
        file = src/filename
        ex.require(hashlib.sha256(file.read_bytes()).hexdigest()==hashes[filename],filename)
        return file
    for file in [folder/(name+'.json'),*folder.glob(stem+'*')]:
        ex.require(file.read_bytes()==checked(file.name).read_bytes(),file.name+' generator changed')
    def trace(ext):
        return checked(stem+'.0.'+ext)
    tab = np.genfromtxt(trace('mass.csv'),names=True,delimiter=',')
    np.testing.assert_allclose(tab['mass_kg'],a['mass_kg'],rtol=5e-6)
    np.testing.assert_array_equal(np.flatnonzero(tab['inv_mass']==0),a['pins'])
    n,sub = len(tab),m['substeps']
    steps = np.genfromtxt(trace('steps.csv'),names=True,delimiter=',')
    np.testing.assert_array_equal(steps['substeps'],sub)
    impulse = np.linalg.norm(a['force_N'],axis=1).sum()/m['hz']
    # The audit contains additional native accelerations after motion starts.
    with trace('config.csv').open() as stream:
        live = {r['key']:float(r['value']) for r in csv.DictReader(stream)}
    force = np.linalg.norm(a['force_N'],axis=1)
    if case!='rest':
        np.testing.assert_allclose(force[0],live['FirstForceN'],atol=1e-8)
        np.testing.assert_allclose(np.max(abs(steps['force_Ns']-force/60)),float(row['extra_Ns']),
                                   rtol=1e-6,atol=1e-15)
    np.testing.assert_allclose(impulse,force.max()*2.5,atol=1e-8)
    x = np.fromfile(trace('stages'),'<f4').reshape(360,sub,-1,n,3)[:,:,-1]
    raw = np.fromfile(trace('raw'),'<f4')[n+1:].reshape(360,-1)[:,2:].reshape(360,3,n,3)
    np.testing.assert_array_equal(x[:,-1],raw[:,1])
    if case=='rest':
        init,vel = np.fromfile(trace('initial'),'<f4').reshape(2,n,3)
        np.testing.assert_array_equal(space(init),a['start_m'])
        np.testing.assert_array_equal(space(vel),a['velocity_m_s'])
    ref = x[:,-1] if case=='rest' else x
    key = 'xyz_sha256' if case=='rest' else 'sha256'
    ex.require(hashlib.sha256(ref.tobytes()).hexdigest()==row[key],name+' trajectory hash')
    np.testing.assert_allclose([live['self_cm']*.01,live['self_friction'],live['body_cm']*.01],
                               [m['contact'][k] for k in ('self_margin_m','friction','body_margin_m')])
    np.testing.assert_allclose([live['DampingCoefficient'],live['BendingElementStiffness']],
                               [m['chaos']['damping'],m['chaos']['bend']])
    pos = np.concatenate([a['start_m'][None],space(x.reshape(-1,n,3))])
    info = ex.result(scene,'Chaos Cloth','UE 5.9.0','CPU',
                     dict(case=name,source=src.name,repeat=0,source_sha256=row[key],
                          source_hash_scope='frames' if case=='rest' else 'substeps',
                          law=row.get('law','stock'),substeps=sub,iterations=m['chaos']['iterations']))
    ex.save(dest,info,dict(time_s=np.arange(len(pos))/(60*sub),position_m=pos))
    run = ex.load(dest)
    stats,series,idx = ex.measure(scene,run)
    ex.write_curve(dest/'curve.csv',series)
    # Revalidate in source units after reading the actual on-disk bundles.
    back = (run[1]['position_m'][1:]*[100,-100,100]).astype('<f4')
    np.testing.assert_array_equal(back,x.reshape(-1,n,3))
    hold = idx[64:76]
    if case=='seams':
        peak = max(float(row['near_pct']),float(row['far_pct']))
        lengths = np.linalg.norm(np.diff(a['uv_m'][a['seam_pairs']],axis=0),axis=-1).sum(0)*1000
        np.testing.assert_allclose(lengths,[float(row[k]) for k in ('first_mm','second_mm')],atol=1e-6)
        np.testing.assert_allclose(series['seam_mm'][hold].mean(),float(row['hold_mm']),atol=1e-6)
    else:
        peak = float(row['peak_pct'])
    if case=='limit':
        for k in ('frame_peak_pct','over_ms','max_area_pct'):
            np.testing.assert_allclose(stats[k],float(row[k]),atol=2e-5)
    if case!='rest':
        value = row['end_mm' if case=='seams' else 'hold_mm']
        np.testing.assert_allclose(series['response_mm'][hold].mean(),float(value),atol=1e-6)
    reported = stats['frame_peak_pct' if case=='rest' else 'peak_pct']
    np.testing.assert_allclose(reported,peak,atol=1e-6,rtol=0)
    uv = a['uv_m'][a['uv_tri']]
    face_area = np.linalg.det(uv[:,1:]-uv[:,:1])/2
    by_pattern = np.bincount(a['tri'].ravel(),weights=np.repeat(face_area*m['density_kg_m2']/3,3))
    return dict(case=name,scene_sha256=info['scene_sha256'],steps=len(pos)-1,
                max_node_mass_delta_pct=abs(by_pattern/a['mass_kg']-1).max()*100,
                mass_g=a['mass_kg'].sum()*1000,impulse_mNs=impulse*1000,
                source_error_pp=abs(reported-peak),**stats)


def build(output, archives=None):
    output.mkdir(parents=True,exist_ok=False)
    index,checks = [],[]
    for case,names in SAMPLES.items():
        if archives:
            src = archives/ARCHIVES[case]
            hashes = {line.split()[1].removeprefix('./'):line.split()[0]
                      for line in (src/'data.sha256').read_text().splitlines()}
            with (REPORT/(case+'.csv')).open() as stream:
                rows = {r['case']:r for r in csv.DictReader(stream) if r['rep']=='0'}
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            folder = Path(tmp)
            prepare(folder,case)
            for name in names:
                path = output/'scenes'/name
                for law in (['stock'] if case=='rest' else ['stock','barrier']):
                    source = name if case=='rest' else name+'_'+law
                    generated = make_scene(folder,name,source)
                    if law=='stock':
                        fingerprint = ex.save(path,*generated)
                        index.append(dict(name=name,sha256=fingerprint))
                    scene = ex.load(path)
                    ex.require(ex.digest(*generated)==fingerprint,source+' paired input')
                    if archives:
                        checks.append(archive_run(folder,src,case,rows[source],scene,
                                                  output/'runs'/source,hashes))
    (output/'index.json').write_text(json.dumps(index,indent=2)+'\n')
    if checks:
        with (output/'replay.csv').open('x') as stream:
            writer = csv.DictWriter(stream,checks[0],lineterminator='\n')
            writer.writeheader()
            writer.writerows(checks)
    print('scenes',len(index),'archived runs',len(checks),'substeps',sum(r['steps'] for r in checks))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--archives',type=Path,help='FabricMechanics archive root for optional replay')
    build(**vars(parser.parse_args()))
