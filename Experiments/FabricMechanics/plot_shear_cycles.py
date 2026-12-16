"""Paired cycles on the same time axis for a freely buckling panel."""
import sys
from pathlib import Path
import numpy as np

root = Path(sys.argv[1])
suffix = '_split_-45_check_+04mN_15mm_s04.sample.0.curve.csv'
free, flat = [np.genfromtxt(root/(fixture+suffix), delimiter=',', names=True)
              for fixture in ('slide','plane')]
np.testing.assert_array_equal(free['mN'][:180], free['mN'][180:])
np.testing.assert_array_equal(free['mN'], flat['mN'])
print('<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="460" viewBox="0 0 1020 460">')
print('<rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" fill="#172f44">')


def text(x, y, label, size=14, anchor='middle'):
    print(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{label}</text>')


def line(x, y, w, h, color='#dbe2ea', width=1):
    print(f'<path d="M{x} {y} l{w} {h}" stroke="{color}" stroke-width="{width}"/>')


text(30,34,'Две одинаковые тяги на одной панели',23,'start')
text(30,61,'Раскрой −45°   ·   Профиль split   ·   Чередование диагоналей   ·   Шаг сетки 15 мм',15,'start')
for x, color, name in [(40,'#135493','Первый цикл'), (255,'#b34d0e','Второй цикл')]:
    line(x,92,25,0,color,3)
    text(x+35,97,name,15,'start')
text(510,97,'Фон отмечает выдержку под нагрузкой 4 мН',15,'start')
for x0, key, label, lo, hi in [(56,'stroke_mm','Ход планки, мм',-4,16),
                               (556,'out_mm','Максимальный выход из плоскости, мм',0,8)]:
    text(x0,135,label,17,'start')
    print(f'<rect x="{x0+105}" y="156" width="70" height="208" fill="#eef1f4"/>')
    for i in range(7):
        x=x0+70*i
        line(x,156,0,208)
        text(x,387,f'{i/2:g}'.replace('.',','))
    for val in range(lo, hi+1, 4 if lo else 2):
        y=364-208*(val-lo)/(hi-lo)
        line(x0,y,420,0,'#8294a4' if val==0 else '#dbe2ea')
        text(x0-12,y+5,val,14,'end')
    for offset,color in [(180,'#b34d0e'),(0,'#135493')]:
        data=free[key][offset:offset+180]
        assert data.min()>=lo and data.max()<=hi
        coords=' '.join(f'{x0+420*i/180:.2f},{364-208*(v-lo)/(hi-lo):.2f}' for i,v in enumerate(data,1))
        print(f'<polyline points="{coords}" stroke="{color}" fill="none" stroke-width="2.4"/>')
    text(x0+210,418,'Время от начала цикла, с',15)
print('</g></svg>')
