"""Traces only. Color is solver, not a quality score."""
from pathlib import Path
import sys

import numpy as np

import cloth_exchange as ex


def plot(suite,out):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="886" viewBox="0 0 1160 886">',
           '<rect width="1160" height="886" fill="#f7f9fb"/>',
           '<g font-family="DejaVu Sans,sans-serif" fill="#172e46" text-anchor="middle">']

    def label(x,y,text,size=16,anchor='middle'):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{text}</text>')

    def line(x1,y1,x2,y2,color='#c7d6de',w=1):
        svg.append(f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{color}" stroke-width="{w}"/>')

    def path(x,y,color,width=2):
        points = ' '.join(f'{a:.2f},{b:.2f}' for a,b in zip(x,y))
        svg.append(f'<polyline fill="none" stroke="{color}" stroke-width="{width}" points="{points}"/>')

    def data(prefix):
        folder, = (suite/'scenes').glob(prefix+'*')
        key = folder.name
        return ex.load(folder),[ex.load(p) for p in (suite/'runs'/(key+'_stock'),
                                suite/'runs'/(key+'_barrier'),out/'runs'/('main__'+key))]

    colors = ['#536b96','#269081','#d25727']
    label(580,38,'01.8.1   •   Тяга и сжатие на одинаковых выкройках',25)
    for i,txt in enumerate(['Chaos','Chaos с барьером 10%','Newton Style3D']):
        x = 228+265*i
        line(x,72,x+30,72,colors[i],4)
        label(x+39,77,txt,16,'start')
    for j,(prefix,text) in enumerate([('pull_+90_16mN_15mm*fast','Полоса по утку'),
                                       ('along_AB_16mN_15mm*fast*','Тяга за B, закреплена A')]):
        x0 = 76+j*562
        label(x0+231,121,text,19)
        label(x0+231,145,'Пик растяжения, %   •   16 мН, рывок, первый цикл',14)
        for value in range(0,61,10):
            y = 390-value*3.7
            line(x0,y,x0+464,y)
            label(x0-23,y+5,value,14)
        for tick in range(4):
            x = x0+tick*464/3
            line(x,168,x,390)
            label(x,411,f'{tick} с',14)
        scene,runs = data(prefix)
        for color,run in zip(colors,runs):
            _,s,_ = ex.measure(scene,run)
            ids = s['time_s']<=3
            path(x0+s['time_s'][ids]*464/3,390-3.7*s['peak_pct'][ids],color,1.7)
    label(580,461,'Сжатие на 60 мм   •   профиль центрального ряда сбоку',20)
    label(580,485,'Без увеличения по высоте. Оба цикла одной записи, расстояние между зажимами 180 мм.',15)
    scene,runs = data('crush*')
    for j,frame in enumerate([75,255]):
        x0 = 92+562*j
        label(x0+207,521,f'Цикл {j+1}   •   кадр {frame}',17)
        line(x0,713,x0+414,713)
        for x in [x0,x0+414]:
            line(x,698,x,728,'#192e42',4)
        for color,run in zip(colors,runs):
            b = run[1]
            i = np.argmin(abs(b['time_s']-frame/60))
            points = b['position_m'][i].reshape(-1,7,3)[:,3]
            _,y,z = (points-points[0]).T*2300
            path(x0-z,713-y,color,2.7)
    svg.append('</g></svg>')
    (out/'style3d.svg').write_text('\n'.join(svg)+'\n')


if __name__=='__main__':
    plot(*map(Path,sys.argv[1:]))
