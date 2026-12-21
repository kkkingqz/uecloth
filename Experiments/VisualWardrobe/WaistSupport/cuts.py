"""Independent checks on recorded positions. Millimetres, Z up, zero-based frames."""
from pathlib import Path
import sys,json,csv,runpy
import numpy as np
from setup_case import matrix,repo
from measure import table,norm,CONTACT
# FitMeasures uses a different module of the same name.
girth=runpy.run_path(str(repo/'Experiments/BakedWardrobe/UEPlayback/Matrix/sections.py'))['girth']
sys.path.insert(0,str(repo/'Experiments/VisualWardrobe/FitCapacity'))
from inputs import MAXIMUM,patterns


def frames(out,name):
    case=out/name
    root=case/'motion'
    with (out/'data'/(name+'.csv')).open() as f:
        history=list(csv.DictReader(f))
    cfg=json.loads((case/'case.json').read_text())
    b,c=cfg['body'],cfg['code']
    limits=np.load(out/('depth_'+b+'.npz'))
    m=dict(np.load(case/'meta.npz'))
    rig=np.load(matrix/b/'rig.npz')
    g=dict(np.load(patterns/c/'pattern.npz'))
    sub=g['panel'][g['face_uv'][:,0]]=='waistband'
    t=g['f'][sub]
    coeff=g['direction_coeff'][sub]
    assert np.array_equal(g['f'],np.load(case/(c+'.npz'))['f'][:int(m['nf'])])
    material=MAXIMUM[str(g['fabric'])]
    hard=np.array([*material,material[2]])
    hip=10*float(rig['hips_z'])
    bones=rig['indices'][np.arange(len(rig['indices'])),np.argmax(rig['weights'],axis=1)]
    area=np.logical_or.reduce([np.char.startswith(rig['labels'][bones],x)
                               for x in ('spine','pelvis','upperleg')])
    f=rig['faces']
    f=f[area[f].all(axis=1)]
    # Exact V05 plane on the full torso and upper-leg selection, each edge once.
    vertices,edges=np.unique(np.unique(np.sort(f[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0),
                             return_inverse=True)
    edges=edges.reshape(-1,2)
    keep=limits['active'][vertices]
    depth=limits['limit'][vertices]
    with np.load(root/'targets.npz') as z:
        poses=z['p'][:,vertices]
        ix=z['index']
        mat=z['m'][:,0]
    if cfg['mode']=='archive':
        body=np.load(root/c/'body.npy',mmap_mode='r')
        cloth=np.load(root/c/'cloth.npy',mmap_mode='r')
    else:
        with np.load(root/c/'trajectory.npz') as z:
            ids=z['ids']
            a=z['x']
            cloth=a[:,len(z['mass']):]
        _,back,src=np.intersect1d(vertices,ids,return_indices=True)
        if cfg.get('limit') in ('depth','both'):
            np.testing.assert_array_equal(np.sort(np.load(root/c/'supported.npy')),np.flatnonzero(limits['active']))
    top=m['top']
    bottom=m['bottom']
    def lengths(p):
        return norm(p-np.roll(p,-1,axis=0))
    def section(x):
        return girth(x[edges],hip)
    def oblique(x,basis,origin):
        return girth(((x-origin)@basis.T)[edges],0.)
    for row in history:
        k=int(row['k'])
        if k<120:
            continue
        def local(p):
            return (p.astype(float)*1000.-mat[k,:,3]*10)@mat[k,:,:3]
        rest=local(poses[ix[k]])
        if cfg['mode']=='archive':
            skin=local(body[k,vertices])
        else:
            skin=rest.copy()
            skin[back]=local(a[k,src])
        shift=skin-rest
        error=norm(shift)
        clipped=skin.copy()
        clipped[keep]=rest[keep]+shift[keep]*np.minimum(1.,depth[keep]/np.maximum(error[keep],1.e-8))[:,None]
        p=local(cloth[k])
        tri=p[t]
        ratio=norm(coeff@(tri[:,1:]-tri[:,:1]))/hard
        ring=p[m['rings'][1]] if 'rings' in m else p[top]
        _,_,basis=np.linalg.svd(ring-ring.mean(0),full_matrices=False)
        tilt=np.degrees(np.arccos(np.clip(abs(basis[-1,2]),0.,1.)))
        item=dict(case=name,k=k,clip=row['clip'],waist_mm=float(row['waist_mm']),hip_mm=float(row['hip_mm']),
                  top_mm=lengths(p[top]).sum(),bottom_mm=lengths(p[bottom]).sum(),active_mm=lengths(ring).sum(),
                  top_max_mm=m['flat']*hard[0 if c=='W49' else 1],
                  ring_max_mm=665*1.02 if c=='W49' else m['flat']*hard[1],
                  pose_mm=section(rest),loaded_mm=section(skin),bounded_mm=section(clipped),
                  tilt_deg=tilt,oblique_mm='',bounded_oblique_mm='',
                  band_ratio_max=ratio.max(),band_over_pct=100.*(ratio.max(1)>1.).mean(),
                  limit_excess_mm=(error[keep]-depth[keep]).max(),
                  limited_points_pct=100.*(error[keep]>depth[keep]).mean())
        center=ring.mean(0)
        item.update(ring_center_above_hip_mm=center[2]-hip,
                    pct_band_below_hip=100.*(p[m['band'],2]<hip).mean(),
                    at_ring_mm='',bounded_at_ring_mm='')
        if tilt<45:
            item.update(oblique_mm=oblique(skin,basis,[0,0,hip]),
                        bounded_oblique_mm=oblique(clipped,basis,[0,0,hip]))
            # Once the belt has fallen past the supported region, do not
            # interpret a section through two separate legs as waist contact.
            if hip-65<center[2]<10*float(rig['waist_z'])+70:
                item.update(at_ring_mm=oblique(skin,basis,center),
                            bounded_at_ring_mm=oblique(clipped,basis,center))
        for key in ['tilt_mm','fold_mm','near_pct','skin_drift_mm','inward_mm','inward_max_mm','belt_peak',
                    'threaded','slide_mm',*CONTACT]:
            item[key]=float(row[key]) if row[key] else ''
        expected=row['belt_mm'] if 'rings' in m else row['edge_mm']
        assert abs(float(expected)-item['active_mm'])<.005
        yield {k:round(float(v),5) if isinstance(v,(float,np.floating)) else v for k,v in item.items()}


if __name__=='__main__':
    out=Path(sys.argv[1])
    for slug in sys.argv[2:]:
        rows=list(frames(out,slug))
        table(out/'cuts'/(slug+'.csv'),rows)
        print(slug,len(rows),flush=True)
