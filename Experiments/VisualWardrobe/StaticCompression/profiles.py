"""Plot pressure-axis displacement along a vertical material line on each torso."""
from pathlib import Path
import sys
import numpy as np
from geometry import Patch, sample, triangles
from series import inputs, save


def section(t,d,center):
    # Ray from the front through the unloaded surface. Carry barycentric
    # coordinates through the deformation, so folds do not switch visible IDs.
    a,b,c=t.transpose(1,0,2)
    u,v=b-a,c-a
    den=u[:,0]*v[:,2]-u[:,2]*v[:,0]
    den[np.abs(den)<1e-12]=np.nan
    for z in range(-100,101,2):
        r=center+[0,0,z]-a
        p=(r[:,0]*v[:,2]-r[:,2]*v[:,0])/den
        q=(u[:,0]*r[:,2]-u[:,2]*r[:,0])/den
        ix=np.flatnonzero((p>=0)&(q>=0)&(p+q<=1))
        if not len(ix):
            yield z,0.
            continue
        i=ix[np.argmin((a[:,1]+p*u[:,1]+q*v[:,1])[ix])]
        yield z,-np.array([1-p[i]-q[i],p[i],q[i]])@d[i,:,1]


def main(library,rigs,reserve,bases,src,dst):
    rows=[]
    for body in 'SBT':
        x,f,_=inputs(body,library,rigs,reserve,bases)
        p=Patch.load(src/body/'chest.L.npz')
        t=x[f[np.isin(f,p.ids).any(axis=1)]]
        d=sample(p,np.load(src/body/'chest.L.npy'),15)
        for z,h in section(t,triangles(d,p),p.center):
            rows.append(dict(body=body,z_mm=z,outward_mm=h))
    save(dst/'profiles.csv',rows)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="920" height="446" viewBox="0 0 920 446">',
         '<rect width="920" height="446" fill="#fafbfd"/>',
         '<g font-family="DejaVu Sans,sans-serif" fill="#27384b" font-size="14">',
         '<text x="36" y="36" font-size="21" font-weight="bold">Вдавливание на 15 мм и вытеснение у краёв</text>',
         '<text x="36" y="64">Грудная область слева · вертикальное сечение по исходным точкам · смещение наружу, мм</text>']
    for v in range(-15,11,5):
        y=200-10*v
        color='#8195a7' if not v else '#dce3ea'
        svg.append(f'<path d="M72 {y}H870" stroke="{color}" /><text x="58" y="{y+5}" text-anchor="end">{v}</text>')
    for z in range(-100,101,25):
        x=471+3.99*z
        svg.append(f'<text x="{x}" y="380" text-anchor="middle">{z}</text>')
    for i,(b,col,dash) in enumerate(zip('SBT',['#145597','#bd4a16','#087c65'],['none','10 4','3 4'])):
        pts=' '.join(f"{471+3.99*r['z_mm']:.1f},{200-10*r['outward_mm']:.1f}" for r in rows if r['body']==b)
        x=320+i*115
        svg.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="3" stroke-dasharray="{dash}"/>')
        svg.append(f'<path d="M{x} 97 h36" stroke="{col}" stroke-width="3" stroke-dasharray="{dash}"/>')
        svg.append(f'<text x="{x+42}" y="102" fill="{col}">Anny {b}</text>')
    svg.append('<text x="470" y="418" text-anchor="middle">Высота относительно центра нагрузки, мм</text></g></svg>')
    (dst/'profiles.svg').write_text('\n'.join(svg)+'\n')


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
