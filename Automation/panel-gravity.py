"""Build a garment-only gravity map using the reference areas used for particle mass."""
import json,sys
from pathlib import Path
import numpy as np

def panels(p):
    g=np.load(p/'shirt.npz')
    tri=g['faces']
    np.testing.assert_array_equal(tri,np.fromfile(p/'shirt.bin','<i4',offset=36).reshape(-1,4)[:,:3])
    names=g['pieces'][g['part']]
    sleeve=np.isin(names,['L_front','R_front','L_back','R_back'])
    assert (sleeve|np.isin(names,['front','back'])).all() and sleeve.any() and not sleeve.all()
    x=np.fromfile(p/'former.bin','<f4').reshape(-1,3)
    x[:,1]+=155 # match the Chaos reference surface in WholeSkin.cpp
    a,b,c=x[tri].transpose(1,0,2)
    area=np.linalg.norm(np.cross(b-a,c-a),axis=1).astype(float)*.5
    def mass(mask):
        return np.bincount(tri[mask].ravel(),np.repeat(area[mask],3),minlength=len(x))*.35/30000
    sleeves,bodice=mass(sleeve),mass(~sleeve)
    total=sleeves+bodice
    assert (total>=1.e-8).all()
    return sleeves/total,total

if __name__=='__main__':
    path=Path(sys.argv[1])
    mode=sys.argv[2]
    fraction,mass=panels(path)
    share=float(np.average(fraction,weights=mass))
    scale={'None':0.,'Full':1.,'Sleeves':fraction,'Bodice':1-fraction,
           'EvenSleeves':share,'EvenBodice':1-share}[mode]
    weights=np.broadcast_to(scale,mass.shape).astype('<f4')
    weights.tofile(path/'panel-gravity.bin')
    record=dict(mode=mode,mass=float(mass.sum()),loaded=float(weights@mass),
                sleeves=share,seam=int(((fraction>0)&(fraction<1)).sum()))
    (path/'panel-load.json').write_text(json.dumps(record,indent=2)+'\n')
    print(record)
