"""First force-extension loop at fixed vs proportional substep counts."""
import csv
import sys
from pathlib import Path

root = Path(sys.argv[1])
print('<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="530" viewBox="0 0 1040 530">')
print('<rect width="100%" height="100%" fill="#fff"/><g font-family="sans-serif" fill="#1b3347">')


def label(x, y, text, size=15, align='start'):
    print(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{align}">{text}</text>')


def line(x, y, dx, dy, color='#dbe2ea', width=1):
    print(f'<path d="M{x} {y} l{dx} {dy}" stroke="{color}" stroke-width="{width}"/>')


label(32, 37, 'Удлинение полосы под тягой, %', 24)
label(32, 66, 'Первый цикл при 60 Гц   ·   Четыре итерации   ·   Сплошная линия — нагружение, пунктир — разгрузка')
grids = [(4, '15', '#224d91'), (6, '10', '#ad4d09'), (8, '7,5', '#03846a'), (12, '5', '#8c389a')]
for j, (n, pitch, color) in enumerate(grids):
    line(64+238*j, 99, 26, 0, color, 4)
    label(98+238*j, 104, f'{pitch} мм')
for panel, (x, top, ticks, title) in enumerate([
        (70, 6, 6, '4 подшага на всех сетках'),
        (574, .8, 4, '4, 6, 8 и 12 подшагов по сетке')]):
    label(x, 151, title, 19)
    for i in range(ticks+1):
        y = 434-258*i/ticks
        line(x, y, 406, 0)
        label(x-12, y+5, f'{i*top/ticks:g}'.replace('.', ','), 14, 'end')
    for i in range(5):
        u = x+101.5*i
        line(u, 176, 0, 258)
        label(u, 457, i, 14, 'middle')
    label(x+203, 483, 'Сила, мН', 15, 'middle')
    for n, pitch, color in reversed(grids):
        sub = n if panel else 4
        with (root/f'grid{n:02}_s{sub:02}_i04_hz060.sample.0.curve.csv').open() as stream:
            data = [(float(row['force_N'])*1000, float(row['length_pct'])) for row in csv.DictReader(stream)]
        for section, dash in [([(0, 0)]+data[:45], 'none'), (data[74:120], '5 4')]:
            points = ' '.join(f'{x+101.5*u:.2f},{434-258*v/top:.2f}' for u,v in section)
            print(f'<polyline fill="none" stroke="{color}" stroke-width="2.2" stroke-dasharray="{dash}" points="{points}"/>')
label(32, 516, 'Вертикальные шкалы различаются. Справа верхняя граница 0,8%, слева 6%.', 14)
print('</g></svg>')
