"""Measured signed displacement, no interpolation across gaps."""
from pathlib import Path
import numpy as np
import sys
d,out=map(Path,sys.argv[1:])
a=np.load(d/'A_tracks.npz')
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="425" viewBox="0 0 1020 425">',
'<rect width="1020" height="425" rx="12" fill="#f2f6fb"/>',
'<g font-family="sans-serif" font-size="15" fill="#1a354f">',
'<text x="30" y="34" font-size="21" font-weight="bold">Anny A · Боковое движение и остановка</text>',
'<text x="30" y="60">Смещение вдоль X относительно скелетной позы, мм</text>']
def x(f):return 72+10*(f-1104)
def y(v):return 219-14*v
for v in [-8,-4,0,4,8]:
    svg.append(f'<path d="M72 {y(v)}h900" stroke="#b8cada"/><text x="48" y="{y(v)+5}" text-anchor="end">{v}</text>')
for f in range(1104,1195,12):
    color='#823058' if f==1140 else '#d2deea'
    svg.append(f'<path d="M{x(f)} 90v255" stroke="{color}"/><text x="{x(f)}" y="367" text-anchor="middle">{f}</text>')
svg.append('<text x="432" y="82" fill="#823058" text-anchor="middle">Стоп</text><text x="970" y="367" text-anchor="end">Кадр</text>')
for i,(j,m,label,c) in enumerate([(0,'instant','Грудь без задержки','#748499'),(0,'full','Грудь','#008380'),
                                (2,'full','Живот','#7744bb'),(3,'full','Плечо','#c36105'),(5,'full','Бедро','#1665b0')]):
    values=a[m+'_mm'][:,j,0]
    pts=' '.join(f'{x(f)},{y(values[f]):.2f}' for f in range(1104,1195))
    start=[72,325,485,645,805][i]
    dash='stroke-dasharray="6 3"' if not i else ''
    svg.append(f'<g stroke="{c}" stroke-width="3" fill="none" {dash}><polyline points="{pts}"/><path d="M{start} 400h35"/></g>')
    svg.append(f'<text x="{start+44}" y="405">{label}</text>')
out.write_text('\n'.join(svg+['</g></svg>','']))
