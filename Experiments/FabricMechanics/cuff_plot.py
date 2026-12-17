"""Geometric feasibility and actual minimum separation are different questions."""
import csv
from pathlib import Path
import sys

out = Path(sys.argv[1])
with (out/'cuff-geometry.csv').open() as f:
    fixtures = {r['case']:r for r in csv.DictReader(f)}
with (out/'cuff-contact.csv').open() as f:
    samples = list(csv.DictReader(f))

ink, muted, teal, rust = '#102e46','#465f71','#006e66','#a73916'
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="640" viewBox="0 0 1000 640">',
       '<rect width="1000" height="640" fill="white"/>']


def label(x,y,s,size=15,color=ink,bold=False,align='start'):
    svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{align}" '
               f'font-family="DejaVu Sans" font-weight="{700 if bold else 400}">{s}</text>')


def rect(x,y,w,h,color):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" rx="4"/>')


label(30,40,'Можно ли разместить манжету с пределом 330 мм?',25,bold=True)
label(30,69,'30 рёбер в кольце, прямая опора. Число в ячейке — достаточный периметр в мм.',16,muted)
label(30,112,'Зазор',16,bold=True)
for j,c in enumerate((320,327,328,330,332,335)):
    x = 155+136*j
    label(x+64,112,f'{c} мм',17,bold=True,align='middle')
    for i,g in enumerate((3,4,5)):
        y=126+i*48
        if j==0:
            label(30,y+27,f'{g} мм',17)
        a = fixtures[f'ring_{c}' if g==4 else f'gap{g}_{c}']
        assert a['section'] in ('witness','impossible')
        good = a['section']=='witness'
        rect(x,y,128,41,'#d9f3e9' if good else '#ffebe3')
        label(x+64,y+27,format(float(a['witness_mm']),'.2f').replace('.',','),18,
              teal if good else rust,True,'middle')
label(30,295,'Есть допустимая форма',15,teal,True)
label(302,295,'Даже нижняя граница выше 330 мм',15,rust,True)
label(30,323,'В столбцах указана окружность опоры с базовым зазором 4 мм. Радиус опоры в столбце постоянный.',15,muted)
rect(30,344,935,2,'#dbe4ea')
label(30,387,'Где теряется зазор на 327 мм',24,bold=True)
label(30,417,'Chaos с коррекцией, последняя итерация через 6 с. Первый из трёх повторов.',16,muted)
for x,name in [(30,'Состояние'),(335,'По вершинам'),(560,'По поверхности'),(808,'Растяжение')]:
    label(x,466,name,16,bold=True)
for i,(stage,name) in enumerate([('before','До контакта'),('contact','После контакта'),('limit','После коррекции')]):
    s, = [r for r in samples if r['case']=='ring_327' and r['solver']=='reverse'
          and r['rep']=='0' and r['stage']==stage]
    y=480+i*46
    rect(30,y,935,41,'#eef5f9' if i!=1 else '#fff0e6')
    label(40,y+27,name,17)
    for x,key,unit in [(335,'vertex_mm',' мм'),(560,'gap_mm',' мм'),(808,'peak_pct','%')]:
        label(x,y+27,format(float(s[key]),'.3f').replace('.',',')+unit,17,
              rust if key=='gap_mm' else ink,key=='gap_mm')
(out/'cuff.svg').write_text('\n'.join(svg+['</svg>'])+'\n')
