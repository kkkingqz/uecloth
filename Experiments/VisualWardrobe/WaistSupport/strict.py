"""Local V04.4 fit diagnostics on a given pose. Never feed a projection into motion."""
from pathlib import Path
import sys,json
import numpy as np
from setup_case import matrix
from measure import table,norm
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'FitCapacity'))
from inputs import previous,patterns,strain,Geometry,MAXIMUM
sys.path.insert(0,str(previous.parent/"2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold/libs"))
from envelope import project


def parts(folder,faces):
    m=dict(np.load(folder/'meta.npz'))
    garment=np.load(folder/'W49.npz')
    g=np.load(patterns/'W49/pattern.npz')
    mask=g['panel'][g['face_uv'][:,0]]=='waistband'
    ids,tri=np.unique(g['f'][mask],return_inverse=True)
    np.testing.assert_array_equal(ids,m['band'])
    fabric=dict(mass=g['mass'][ids],f=tri.reshape(-1,3),direction_coeff=g['direction_coeff'][mask])
    hard=MAXIMUM['denim']
    yield 'waist',ids,Geometry(previous/'geometry.so',faces,fabric),np.tile([*hard,hard[-1]],(len(tri),1))
    # A deliberately relaxed test on the separate strip. Bound only the arc
    # direction, without any extra assumptions about width, bending or shear.
    rings=m['rings']
    n=rings.shape[1]
    f=garment['f'][int(m['nf']):int(m['nf'])+4*n]
    ids,tri=np.unique(f,return_inverse=True)
    np.testing.assert_array_equal(ids,rings.ravel())
    coeff=np.empty((len(f),1,2))
    for i,face in enumerate(tri.reshape(-1,3)):
        j=i//4
        s=(face%n-j)%n
        assert s.max()==1
        uv=np.stack([s*m['delta'][j],face//n],axis=1)
        coeff[i,0]=np.linalg.inv(uv[1:]-uv[:1])[0]
    strip=dict(mass=garment['mass'][ids],f=tri.reshape(-1,3),direction_coeff=coeff)
    yield 'strap',ids,Geometry(previous/'geometry.so',faces,strip),np.full((len(f),1),1.02)


def run(out,name):
    folder=out/name
    block=folder/'motion'
    cfg=json.loads((folder/'case.json').read_text())
    rig=np.load(matrix/'B/rig.npz')
    tests=list(parts(folder,rig['faces']))
    limits=np.load(out/'depth_B.npz')
    use=limits['active']
    steps=np.arange(120,181)
    with np.load(block/'targets.npz') as z:
        targets=z['p'][z['index'][steps]].astype(float)*1000
    with np.load(block/'W49/trajectory.npz') as z:
        x=z['x'][steps].astype(float)*1000
        skin=targets.copy()
        skin[:,z['ids']]=x[:,:len(z['ids'])]
        cloth=x[:,len(z['mass']):]
    readings=[]
    for j,k in enumerate(steps):
        for depth in (False,True):
            body=skin[j].copy()
            if depth:
                d=body[use]-targets[j,use]
                body[use]=targets[j,use]+d*np.minimum(1.,limits['limit'][use]/np.maximum(norm(d),1.e-8))[:,None]
            for part,ids,geo,cap in tests:
                p=cloth[j,ids]
                trace=[]
                q=project(geo,body,p,cap,trace)
                status=trace[-1][2] if trace else 'unchanged'
                ratio=np.max(strain(geo.g,q)/cap)
                gap=geo.closest(body,q)[0].min()
                hit=geo.pairs(body,[q])[0]
                ok=status in ('Solved','AlmostSolved','unchanged') and ratio<=1 and gap>0 and not hit[:2].any()
                readings.append(dict(case=name,part=part,k=k,depth=int(depth),status=status,
                    raw_ratio=round(float((strain(geo.g,p)/cap).max()),6),
                    candidate_ratio=round(float(ratio),6),candidate_gap_mm=round(float(gap),4),
                    shift_mm=round(float(norm(p-q).max()),4),body=hit[0],self=hit[1],ok=int(ok)))
        if k%10==0:
            print(name,k,[r['status'] for r in readings[-4:]],flush=True)
    table(out/'local'/(name+'.csv'),readings)


if __name__=='__main__':
    for name in sys.argv[2:]:
        run(Path(sys.argv[1]),name)
