"""Plot the measured first cycle, with no smoothing or extrapolation."""
import csv
from pathlib import Path
import sys

root = Path(sys.argv[1])
print('<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="560" viewBox="0 0 1100 560">')
print('<rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" fill="#203346">')


def text(x, y, label, size=15, anchor='start'):
    print(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{label}</text>')


def line(x, y, w, h, color='#dbe2ea', width=1):
    print(f'<path d="M{x} {y} l{w} {h}" stroke="{color}" stroke-width="{width}"/>')


def legend(x, y, color, label):
    line(x, y, 22, 0, color, 3)
    text(x+30, y+5, label, 14)


def curve(name, color, x0, field, xmax, ymax, ymin, loop=False):
    with (root/f'{name}.sample.0.curve.csv').open() as f:
        data = [(float(r[field]), float(r['length_pct'])) for r in csv.DictReader(f)]
    sections = [([(0,0)]+data[:45], 'none'), (data[74:120], '6 4')] if loop else [([(0,0)]+data[:180], 'none')]
    for points, dash in sections:
        coords = ' '.join(f'{x0+444*x/xmax:.2f},{448-260*(y-ymin)/(ymax-ymin):.2f}' for x,y in points)
        print(f'<polyline points="{coords}" stroke="{color}" fill="none" stroke-width="2.4" stroke-dasharray="{dash}"/>')


navy, teal, gold = '#244998', '#008072', '#ba460b'
text(32, 38, 'Продольное удлинение полосы, %', 25)
text(32, 67, 'Первый цикл   ·   Сетка 15 мм   ·   60 Гц   ·   4 подшага по 4 итерации')
text(65, 107, 'Тяга до 16 мН', 20)
text(600, 107, 'Тяга до 4 мН вдоль мягкого утка', 20)
legend(65, 135, navy, 'Основа')
legend(188, 135, teal, 'Уток')
legend(283, 135, gold, 'Уток с жёсткой диагональю')
legend(600, 135, teal, 'Нарастание за 750 мс')
legend(830, 135, gold, 'Нарастание за 150 мс')
text(65, 163, 'Пунктир показывает разгрузку', 14)
text(600, 163, 'Пиковая сила и суммарный импульс одинаковы', 14)
for x0, xmax, ticks, label, levels in [(65,16,4,'Сила, мН',range(0,17,4)), (600,3,6,'Время, с',range(-2,6))]:
    for i in range(ticks+1):
        x = x0+444*i/ticks
        line(x, 188, 0, 260)
        text(x, 472, f'{i*xmax/ticks:g}'.replace('.',','), 14, 'middle')
    for v in levels:
        y = 448-260*(v-levels[0])/(levels[-1]-levels[0])
        line(x0, y, 444, 0, '#9cadbd' if v==0 else '#dbe2ea')
        text(x0-12, y+5, v, 14, 'end')
    text(x0+222, 503, label, 15, 'middle')
for name, color in [('split_warp',navy), ('split_weft',teal), ('locked_weft',gold)]:
    curve(name+'_16mN_grid4_s04',color,65,'mN',16,16,0,True)
for suffix, color in [('_fast',gold), ('',teal)]:
    curve('split_weft_04mN_grid4_s04'+suffix,color,600,'s',3,5,-2)
text(32, 540, 'Коэффициенты основы и утка 100 и 1,25. Диагональ 0,5, в опыте с жёсткой диагональю 40.', 14)
print('</g></svg>')
