"""SVG of the first load cycle from the recorded small-load samples."""
from pathlib import Path
import sys

import numpy as np

folder = Path(sys.argv[1])
print('<svg xmlns="http://www.w3.org/2000/svg" width="940" height="475" viewBox="0 0 940 475">')
print('<rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" fill="#23354a">')


def text(x, y, label, size=14, anchor='start'):
    print(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{label}</text>')


def line(x1, y1, x2, y2, color='#dadee5', width=1):
    print(f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{color}" stroke-width="{width}"/>')


text(32, 35, 'Пиковое удлинение на полосе по кадрам, %', 22)
text(32, 60, 'Тяга до 0,004 Н   ·   60 Гц   ·   сетка 15 мм   ·   первый цикл')
for f, end, label in [(0, 45, 'Нагрузка'), (45, 75, 'Выдержка'), (75, 120, 'Разгрузка'), (120, 180, 'Покой')]:
    text(56+(f+end)*1.8, 100, label, 13, 'middle')
for f in [0, 45, 75, 120, 180]:
    line(56+3.6*f, 115, 56+3.6*f, 414)
    text(56+3.6*f, 437, f, 13, 'middle')
for v in range(7):
    y = 414-48*v
    text(40, y+4, v, 13, 'end')
    line(56, y, 704, y, '#ba3037' if v == 2 else '#dadee5')
text(718, 323, 'Предел 2%')
text(705, 460, 'Кадр', 13, 'end')
for j, (case, label, color) in enumerate([
        ('30_base', '2 подшага', '#184f97'), ('41_project', '2 + коррекция', '#c75c05'),
        ('33_sub4', '4 подшага', '#037d68'), ('34_sub8', '8 подшагов', '#783c9e')]):
    data = np.genfromtxt(folder/(case+'.0.csv'), names=True, delimiter=',')
    coords = ' '.join(f'{56+3.6*i:.1f},{414-48*v:.2f}' for i, v in enumerate([0, *data['peak_pct'][:180]]))
    print(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.6"/>')
    line(726, 152+30*j, 751, 152+30*j, color, 3)
    text(760, 157+30*j, label)
print('</g></svg>')
