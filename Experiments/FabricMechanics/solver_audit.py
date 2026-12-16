"""Read back the 01.0 controls. Numeric checks here test logging and units only."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from measure import measure, read


def rows(file):
    with file.open() as f:
        return list(csv.DictReader(f))


def numeric(file):
    return np.genfromtxt(file, delimiter=',', names=True, dtype=float)


def vector_length(x):
    return np.linalg.norm(x, axis=-1)


def check_schedule(steps, cfg):
    sub, it = cfg['sub'], cfg['iterations']
    hz = cfg.get('clock', {}).get('hz', 60)
    np.testing.assert_array_equal(steps['frame'], np.arange(1,6*hz+1))
    for key, expected in [('substeps',sub),('iterations',sub*it),('post_calls',sub*it),
                          ('refresh',sub),('inside_passes',12 if cfg.get('probe')==5 or cfg.get('layout',{}).get('law_id') else 0),
                          ('post_passes',cfg['passes'])]:
        np.testing.assert_equal(steps[key], expected, err_msg=key)
    for field in ('dt_min','dt_max','elapsed'):
        np.testing.assert_allclose(steps[field],1/(hz if field=='elapsed' else hz*sub),rtol=1e-6)
    np.testing.assert_equal(steps['body_max'].max()>0, bool(cfg['ring']))


def check_steps(steps, cfg, drive, free_mass):
    check_schedule(steps, cfg)
    np.testing.assert_equal(steps['dynamic_max'],0)
    impulse = drive[:,0].astype(float)/60
    distributed = cfg.get('probe',0)!=0
    weight = free_mass*9.81/60 if cfg['gravity'] else 0.
    # Measured force also includes the native external forces (e.g. gravity).
    np.testing.assert_allclose(steps['delta_Ns'],0 if distributed else impulse, atol=1e-10,rtol=1e-5)
    np.testing.assert_allclose(steps['force_Ns'],weight+(impulse if distributed else 0),atol=1e-10,rtol=1e-5)


def snapshot(table, last=360):
    start = table[table['frame']==1]
    assert len(start)>0 and len(table)==3*len(start)
    for f in (75,last):
        other = table[table['frame']==f]
        for key in table.dtype.names[1:]:
            np.testing.assert_array_equal(start[key],other[key],err_msg=key)
    return start


def read_constraints(file, rep, rest3d=False):
    cfg,x,tri,uv,*_ = read(file,rep)
    prefix = f'{file}.{rep}'
    state = {r['key']:float(r['value']) for r in rows(Path(prefix+'.config.csv'))}
    assert np.isfinite(list(state.values())).all()
    assert state['MassMode']==2 and state['legacy']==0 and state['rest3d']==rest3d
    expected_rules = {'XAnisoSpringConstraints','BendingElementConstraints','MaximumDistanceConstraints',
                      'BackstopConstraints','SelfCollisionConstraints','SkinnedTriangleCollisionsConstraint'}
    assert {k for k,v in state.items() if k.endswith(('Constraint','Constraints')) and v}==expected_rules
    assert state['rules']==5 and state['post_rules']==2
    steps = numeric(prefix+'.steps.csv')
    mass = numeric(prefix+'.mass.csv')
    np.testing.assert_array_equal(mass['particle'],np.arange(len(x)))
    inv = np.fromfile(prefix+'.raw','<f4',len(x),offset=4)
    np.testing.assert_allclose(mass['inv_mass'],inv,rtol=1e-6)
    active = inv>0
    np.testing.assert_allclose(inv[active]*mass['mass_kg'][active],1,rtol=1e-6)
    xyz = x[tri].astype(float)
    area3 = vector_length(np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]))/2
    area2 = abs(np.linalg.det(uv[:,1:]-uv[:,:1]))/2
    # Density is globally rescaled to give pattern mass on the placed mesh.
    density = .17*area2.sum()/area3.sum()
    np.testing.assert_allclose(state['MassValue'],density,rtol=2e-6)
    per_node = np.bincount(tri.ravel(),weights=np.repeat(area3*density/30000,3))
    np.testing.assert_allclose(mass['mass_kg'],np.maximum(per_node,state['MinPerParticleMass']),rtol=4e-6)
    springs = snapshot(np.genfromtxt(prefix+'.springs.csv',delimiter=',',names=True,
                                     dtype=None,encoding='utf8'), len(steps))
    bend = snapshot(numeric(prefix+'.bending.csv'), len(steps))
    mapped = cfg.get('layout',{}).get('mapped',False)
    np.testing.assert_equal(springs['mapped'],int(mapped))
    axes = ['warp','weft','bias']
    k = np.array([cfg['warp'],cfg.get('weft',100),cfg.get('bias',40)])*cfg['multiplier']
    effective = np.broadcast_to(k,(len(springs),3))
    if mapped:
        # Chaos averages the per-particle multipliers over two or three
        # spring endpoints, independent of the barycentric attachment.
        weights = np.fromfile(str(file)+'.mix','<f4').astype(float)
        assert weights.shape==(len(x),)
        ids = np.stack([springs[key] for key in ('i','j','k')],axis=1)
        count = (ids>=0).sum(axis=1)
        mix = np.where(ids>=0,weights[ids],0).sum(axis=1)/count
        effective = k+mix[:,None]*([100,100,40]-k)
    for j,(key,value) in enumerate(zip(axes,k)):
        assert state['XPBDAnisoSpringStiffness'+key.title()]==value
        if mapped:
            np.testing.assert_allclose(springs[key],effective[:,j],rtol=1e-7)
        else:
            np.testing.assert_equal(springs[key],value)
    mix = np.column_stack([springs[key+'_mix'] for key in axes])
    np.testing.assert_allclose(mix.sum(axis=1),1,atol=2e-6)
    np.testing.assert_allclose((mix*effective).sum(axis=1),springs['stiffness'],rtol=2e-6)
    np.testing.assert_allclose(springs['damping'],.1,rtol=1e-6)
    edges = np.count_nonzero(springs['kind']=='edge')
    # Constraints joining two pinned points are omitted.
    nx = cfg.get('cells', 4)
    ny = nx if cfg.get('probe') in (6, 7) else nx*4
    strip_edges = 3*nx*ny + ny + (nx if cfg.get('metric',{}).get('corner') else 0)
    expected = (608,384,544) if cfg['ring'] else (strip_edges,2*nx*ny,3*nx*ny-nx-ny)
    layout = cfg.get('layout', {})
    if layout.get('load'):
        expected = (strip_edges+nx//2+1,2*nx*ny,3*nx*ny-nx-ny)
    if layout.get('fixture') == 'biax':
        expected = (3*nx*nx+2*nx,2*nx*nx,3*nx*nx-2*nx)
    if layout.get('fixture') == 'sag':
        # Two triangles along the clamp border still form a hinge.
        free_rows = ny - ny//8
        expected = ((3*nx+1)*free_rows, 2*nx*free_rows, (3*nx-1)*free_rows)
    if layout.get('fixture') in ('crush','plates','twist'):
        expected = (strip_edges-nx,2*nx*ny,3*nx*ny-nx-ny)
    assert (edges,len(springs)-edges,len(bend)) == expected
    exponent = 120*steps['dt_min'][0]/cfg['iterations']
    for key in ('stiffness','buckling'):
        stiffness = cfg['bend'] if key=='stiffness' else layout.get('high', cfg['bend'])
        fit = (1000**stiffness-1)/999
        np.testing.assert_allclose(bend[key],1-(1-fit)**exponent,atol=1e-7)
    return state, steps, mass, springs, bend


def audit_sample(file, rep):
    cfg,x,tri,uv,drive,_,free_g,_,_ = read(file,rep)
    state, steps, mass, springs, bend = read_constraints(file,rep)
    check_steps(steps,cfg,drive,free_g/1000)
    k = np.array([cfg['warp'],cfg.get('weft',100),cfg.get('bias',40)])*cfg['multiplier']
    edges = np.count_nonzero(springs['kind']=='edge')
    # Independent lengths for the actual attachment points selected by Chaos.
    # This does not test invariance of those attachments under re-placement (01.1).
    edge_uv = {}
    corners = {}
    for face,points in zip(tri,uv):
        corners[tuple(sorted(face))] = dict(zip(face,points))
        for j,p in enumerate(face):
            edge_uv[tuple(sorted((p,face[j-1])))] = vector_length(points[j]-points[j-1])
    lengths = []
    for s in springs:
        i,j,h = s['i'],s['j'],s['k']
        if s['kind']=='edge':
            lengths.append(edge_uv[tuple(sorted((i,j)))])
        else:
            assert s['kind']=='axial' and 0<=s['bary']<=1
            face = corners[tuple(sorted((i,j,h)))]
            lengths.append(vector_length(face[i]-face[h]-s['bary']*(face[j]-face[h])))
    error_mm = 10*abs(np.array(lengths)-springs['rest_cm'])
    np.testing.assert_allclose(lengths,springs['rest_cm'],atol=3e-6)
    info = measure(file,rep)
    result = dict(case=file.stem,rep=rep,substeps=cfg['sub'],iterations=cfg['iterations'],
                  dt_ms=steps['dt_min'].min()*1000,contact_inits=int(steps['refresh'].sum()),
                  edges=edges,axial=len(springs)-edges,bends=len(bend),mass_g=1000*mass['mass_kg'].sum(),
                  free_g=free_g,warp=k[0],weft=k[1],bias=k[2],bend_step=bend['stiffness'][0],
                  rest_angle_deg=np.degrees(abs(bend['rest_rad']).max()),rest_error_mm=error_mm.max(),
                  impulse_Ns=steps['delta_Ns'][74],external_Ns=steps['force_Ns'][74],
                  peak_pct=info['max_post_pct'],pre_pct=info['max_pre_pct'],
                  length75_pct=info['length_pct_75'],length360_pct=info['length_pct_360'],
                  step_ms=info['step_ms'],extra_ms=info['extra_ms'],xyz_sha256=info['xyz_sha256'])
    return state,result


def check_corruption(root):
    # Only modify copies in memory. The original traces remain immutable.
    file = root/'base.sample'
    cfg,_,_,_,drive,_,free_g,_,_ = read(file,0)
    measured = numeric(str(file)+'.0.steps.csv')
    for field in ('delta_Ns','dt_min','iterations','refresh','inside_passes'):
        changed = measured.copy()
        changed[field][74] += 1
        try:
            check_steps(changed,cfg,drive,free_g/1000)
        except AssertionError:
            continue
        raise ValueError(f'undetected trace corruption in {field}')


def check_archive(root, archive):
    previous = dict(base='30_base',limit10='31_limit10',stiff='32_stiff',sub4='33_sub4',
                    sub8='34_sub8',iter8='35_iter8',warp='38_warp400',project='41_project')
    for name,old in previous.items():
        file, ref = root/(name+'.sample'), archive/(old+'.sample')
        assert file.read_bytes()==ref.read_bytes()
        for rep in range(3):
            # Ignore timings. Compare every particle before and after postprocess and its velocity.
            current = read(file,rep)[-1]
            prior = read(ref,rep)[-1]
            assert current.tobytes()==prior.tobytes(), (name,rep)
    print('archive: 24 trajectories match')


def summarize(root):
    report = []
    manifest = dict(engine=json.loads((root/'engine.json').read_text()),
                    project_head=(root/'head').read_text().strip(),sources='sources.sha256',
                    inputs_and_traces='data.sha256',frames=360,sampled_frames=[1,75,360],samples={})
    for file in sorted(root.glob('*.sample')):
        config = json.loads(file.with_suffix('.json').read_text())
        variants = []
        for repeat in range(3):
            state,result = audit_sample(file,repeat)
            variants.append(state)
            report.append(result)
        assert variants[0]==variants[1]==variants[2]
        manifest['samples'][file.stem] = dict(request=config,live=variants[0],repeats=3)
    assert len(report)==42
    check_corruption(root)
    for rep in range(3):
        cases = {r['case']:r for r in report if r['rep']==rep}
        assert cases['zero']['peak_pct']==0
        assert cases['base']['xyz_sha256']==cases['limit10']['xyz_sha256']==cases['seam']['xyz_sha256']
        assert cases['stiff']['xyz_sha256']!=cases['base']['xyz_sha256']
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    with (root/'audit.csv').open('w') as f:
        out = csv.DictWriter(f,report[0],lineterminator='\n')
        out.writeheader()
        for row in report:
            out.writerow({k:f'{v:.9g}' if isinstance(v,(np.floating,float)) else v for k,v in row.items()})


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--archive',type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with Python assertions enabled')
    summarize(args.root)
    print('audit: 42 runs, 15120 frames, 5 negative controls verified')
    if args.archive:
        check_archive(args.root,args.archive)
