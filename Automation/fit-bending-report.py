"""Compare the first second of identical 240 Hz calls with immediate vs ramped bending."""
import json,sys,runpy
from pathlib import Path
import numpy as np
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
root=Path(sys.argv[1])
result=[]
for mode in ('Chaos','LargerChaos'):
    for prefix in ('','bending-'):
        base=Path((root/(prefix+mode+'.path')).read_text().strip())
        p=next(base.glob('Hold-*-sport'))
        mesh=np.load(p/'shirt.npz')
        width=p.name.split('-')[2]
        spec=json.loads((root/'grid'/'A'/('width-'+width)/'pattern.json').read_text())
        theta=np.deg2rad(spec['sleeve']['slope_degrees'])
        grain=np.array([[0.,1.],[np.cos(theta),-np.sin(theta)],[-np.cos(theta),-np.sin(theta)]])[mesh['part']%3]
        tri=mesh['faces']
        flat=mesh['rest'][tri].astype(float)
        coeff=np.stack((grain,grain[:,::-1]*[1,-1]),axis=1)@np.linalg.inv(flat[:,1:]-flat[:,:1])
        x=audit['trace'](p,'fit-chaos')
        assert len(x)==240
        hits,folds,_=audit['check'](p,'fit-chaos',240)
        scale=[]
        for i in range(0,len(x),8):
            pts=x[i:i+8,13348:][:,tri]
            scale.extend(np.linalg.norm(coeff@(pts[:,:,1:]-pts[:,:,:1]),axis=3).max(1))
        scale=np.array(scale)
        high=audit['first']((scale>[1.400001,1.600001]).any(1))
        row=dict(width=width,ramp=bool(prefix),first_along=round(scale[0,0],5),first_across=round(scale[0,1],5),
                 first_over=high+1 if high!='' else '',first_cross=audit['first'](hits)+1 if hits.any() else '',
                 crossings=int((hits>0).sum()),folds=int((folds>0).sum()),peak_along=round(scale[:,0].max(),4),
                 peak_across=round(scale[:,1].max(),4))
        result.append(row)
        print(row,flush=True)
audit['table'](root/'bending.csv',result)
