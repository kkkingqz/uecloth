"""Represent a single Bezier side seam as two exact halves for the existing cutter."""
from common import *
import numpy as np

def convert(src,dst):
    dst.mkdir()
    obj=json.loads((src/'teagan32.json').read_text())
    def evaluate(p,u):
        a,b,c,d=p
        return a*(1-u)**3+3*b*u*(1-u)**2+3*c*u*u*(1-u)+d*u**3
    for name in ('front','back'):
        seam=obj['parts'][name]['seam']
        assert seam[2][0]=='curve' and len(seam)==9
        p=np.array([seam[1][-1],*seam[2][1:]])
        a,b,c=(p[1:]+p[:-1])/2
        u,v=(a+b)/2,(b+c)/2
        mid=(u+v)/2
        for i,part in enumerate([[p[0],a,u,mid],[mid,v,c,p[-1]]]):
            for t in np.linspace(0,1,101):
                assert np.allclose(evaluate(p,(t+i)/2),evaluate(part,t),rtol=0,atol=1e-10)
        seam[2:3]=[['curve',a.tolist(),u.tolist(),mid.tolist()],['curve',v.tolist(),c.tolist(),p[-1].tolist()]]
    (dst/'teagan32.json').write_text(json.dumps(obj))
    (dst/'source.sha256').write_text(sha(src/'teagan32.json'))

if __name__=='__main__':
    study=Path(sys.argv[1])
    out=fresh('Teagan_straight_side_seam_import')
    print(out,flush=True)
    for item in ['straight','changed']:convert(study/item,out/item)
    dress(out/'test',study/'D/avatar',out/'straight',32)
