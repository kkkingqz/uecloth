"""Draw recorded response, including substep maxima that fall between frames."""
import sys
from pathlib import Path

import numpy as np


root = Path(sys.argv[1])
print('<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="760" viewBox="0 0 1120 760">')
print('<rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" fill="#172f44">')


def text(x,y,label,size=15,anchor='start'):
    print(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{label}</text>')


def line(x,y,x1,y1,color,weight=1,dash='none'):
    print(f'<path d="M{x} {y}L{x1} {y1}" stroke="{color}" stroke-width="{weight}" stroke-dasharray="{dash}"/>')


text(35,39,'Тяга по утку при заданном пределе 10%',26)
text(35,70,'Полоса 60 × 240 мм   ·   Нагрузка 16 мН   ·   Сетка 15 мм   ·   Четыре подшага   ·   Первый цикл',17)
styles = [('stock','Chaos','#405670','none',36),('hard','Предел','#bb5210','none',190),
          ('early','Ранний рост','#9661bd','6 3',362),('combined','Рост и предел','#186fc2','none',590),
          ('barrier','Барьер','#008066','none',829)]
for law,label,color,dash,start in styles:
    line(start,102,start+40,102,color,3,dash)
    text(start+49,108,label,17)
for i,fast in enumerate(('', '_fast')):
    left = 68+i*544
    width = 458
    text(left+width/2,148,('Набор нагрузки за 750 мс','Набор нагрузки за 150 мс')[i],19,'middle')
    data = {}
    for law,*_ in styles:
        name = f'pull_+90_16mN_15mm_s04_+0.00_normal_cap10{fast}_{law}.sample.0.curve.csv'
        data[law] = np.genfromtxt(root/name, names=True, delimiter=',')[:180]
    for field,label,base,top in [('peak_pct','Максимум по всем граням и подшагам, %',389,30),
                                ('length_pct','Среднее удлинение полосы, %',650,20)]:
        text(left,base-205,label,16)
        bottom = -5 if field=="length_pct" else 0
        scale = 185/(top-bottom)
        zero = base + bottom*scale
        for level in range(bottom,top+1,5):
            y = zero-level*scale
            line(left,y,left+width,y,'#d9e2e8')
            text(left-12,y+5,level,13,'end')
        for sec in range(4):
            x = left+sec*width/3
            line(x,base-185,x,base,'#d9e2e8')
            text(x,base+21,f'{sec} с',13,'middle')
        if field=='peak_pct':
            line(left,base-10*scale,left+width,base-10*scale,'#c0313c',1.8,'3 3')
        for law,_,color,dash,_ in styles:
            points = [f'{left},{zero}']
            for time,y in zip(data[law]['s'],data[law][field]):
                points.append(f'{left+time*width/3:.2f},{zero-y*scale:.2f}')
            print(f'<polyline points="{" ".join(points)}" stroke="{color}" stroke-dasharray="{dash}" stroke-width="2" fill="none"/>')
line(37,707,77,707,'#c0313c',2,'3 3')
text(87,712,'Локальный предел 10%. На нижних графиках усреднена длина продольных линий сетки.',16)
text(37,740,'Даже при среднем удлинении менее 10% отдельные участки могут выйти за предел.',16)
print('</g></svg>')
