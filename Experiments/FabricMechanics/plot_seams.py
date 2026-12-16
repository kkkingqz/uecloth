"""Map the peak substep of each run to the same undeformed strip."""
import csv
import sys
from pathlib import Path

import numpy as np

from measure import read
from samples import strain


def plot(root, output):
    with (root/'seams.csv').open() as stream:
        cases = {r['case']:r for r in csv.DictReader(stream) if r['rep']=='0'}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="660" viewBox="0 0 1160 660">',
           '<rect width="1160" height="660" fill="#f7f9fb"/>',
           '<g font-family="DejaVu Sans,sans-serif" fill="#172e46" text-anchor="middle">']
    def label(x,y,s,size=16):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{s}</text>')

    def line(x,y,w,h,style):
        svg.append(f'<path d="M{x} {y}l{w} {h}" {style} fill="none"/>')

    colors = ['#dcebf1','#9bcede','#53abae','#f4ce78','#f49455','#cc5138','#822341']
    bounds = [2,5,10,15,20,30]
    seam = 'stroke="#132b48" stroke-width="2.8" stroke-dasharray="6 4"'
    grip = 'stroke="#152330" stroke-width="5"'
    label(580,38,'01.7   •   Главное растяжение в момент пика каждого опыта',25)
    label(580,68,'Исходная сетка 15 мм, нагрузка 16 мН, плавный набор. Пунктир показывает общий ряд узлов.')
    for j,(join,load) in enumerate([('across',''),('along','_right')]):
        label(290+580*j,112,['A сверху, B снизу','A слева, B справа'][j],20)
        for k,law in enumerate(('stock','barrier')):
            cx = 160+260*k+580*j
            x0,y0 = cx-45,178
            key = f'{join}_AB_16mN_15mm_s04_w50{load}_{law}'
            row = cases[key]
            f,s = int(row['worst_frame']),int(row['worst_sub'])
            file = root/(key+'.sample')
            cfg,x,tri,uv,*_ = read(file,0)
            stages = np.fromfile(f'{file}.0.stages','<f4').reshape(360,cfg['sub'],len(x),3)
            e = (strain(stages[f-1,s-1].astype(float),tri,uv)[0]-1)*100
            np.testing.assert_allclose(e.max(),max(float(row[a]) for a in ('near_pct','far_pct')))
            label(cx,147,['Chaos','Барьер 10%'][k],18)
            xy = (x[:,[0,2]]-x[0,[0,2]])*[15,-15]+[x0,y0]
            for face,band in zip(tri,np.digitize(e,bounds)):
                points = ' '.join(f'{u:g},{v:g}' for u,v in xy[face])
                svg.append(f'<polygon points="{points}" fill="{colors[band]}" stroke="#ffffff" stroke-width=".45"/>')
            if j:
                line(cx,y0,0,360,seam)
            else:
                line(x0,y0+180,90,0,seam)
            line(x0,y0,22.5 if j else 90,0,grip)
            line(x0+(67.5 if j else 0),y0+360,22.5 if j else 90,0,grip)
            label(cx,570,f'Пик {e.max():.2f}%'.replace('.',','),19)
            label(cx,593,f'Кадр {f}, подшаг {s}',14)
    for i,txt in enumerate(['&lt; 2','2–5','5–10','10–15','15–20','20–30','≥ 30']):
        xx = 37+99*i
        svg.append(f'<rect x="{xx}" y="622" width="19" height="19" fill="{colors[i]}"/>')
        label(xx+54,637,txt+'%',14)
    label(930,637,'Сверху показан зажим, снизу — тяга.',15)
    output.write_text('\n'.join(svg+['</g></svg>','']))


if __name__=='__main__':
    plot(*map(Path,sys.argv[1:]))
