"""Plot the measured lateral drift of a straight pull and the actual mesh."""
from pathlib import Path
import sys

import numpy as np

from measure import read

root = Path(sys.argv[1])
print('<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="620" viewBox="0 0 1020 620">')
print('<rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" fill="#172f44">')


def text(x, y, label, size=15, anchor='middle'):
    print(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{label}</text>')


text(32,36,'Куда уходит край при прямой тяге за уток',24,'start')
text(32,65,'Полоса 60 × 240 мм   ·   Сетка 15 мм   ·   Сила 4 мН вниз   ·   Одинаковая ориентация нитей',16,'start')
for center, diag, label, color in [(170,'slash','Диагонали /','#135493'),
                                   (510,'back','Диагонали \\','#a4460c'),
                                   (850,'check','Чередование','#037363')]:
    f = root/f'pull_split_+90_{diag}_+04mN_15mm_s04.sample'
    cfg, x, tri, _, _, _, _, _, states = read(f,0)
    pos = states[63:75,1].mean(axis=0,dtype=float)
    delta = (pos-x).reshape(17,5,3).mean(axis=1)*10
    # Magnify row translation only. Do not change row width.
    shift = np.repeat(delta[:,0],5)
    xx = center + ((pos[:,0]-x[0,0])*10-30 + 19*shift)*1.48
    yy = 124+(x[0,2]-pos[:,2])*14.8
    text(center,99,label,18)
    for face in tri:
        points = ' '.join(f'{xx[i]:.2f},{yy[i]:.2f}' for i in face)
        print(f'<polygon points="{points}" fill="{color}" fill-opacity=".09" stroke="{color}" stroke-width=".8"/>')
    print(f'<path d="M{center} 115v392" stroke="#36414d" stroke-width="1.5" stroke-dasharray="5 4"/>')
    print(f'<path d="M{center-48} 124h96" stroke="#203346" stroke-width="5"/>')
    text(center,534,f'{delta[-1,0]:+.3f} мм'.replace('.',','),21)
    text(center,558,f'По тяге  {(-delta[-1,2]):.2f} мм'.replace('.',','))
text(32,598,'Боковое смещение центров рядов увеличено в 20 раз. Подписи дают фактические значения на выдержке.',15,'start')
print('</g></svg>')
