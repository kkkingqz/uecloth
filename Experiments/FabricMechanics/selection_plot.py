"""Side-by-side first frame displacement and local strain in Chaos."""
import csv
from pathlib import Path
import sys

out = Path(sys.argv[1])
rows = list(csv.DictReader((out/'handoff.csv').open()))
assert len(rows) == 48
ink, muted, stock, reverse = '#132f45', '#44617a', '#356ba2', '#007864'
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="628" viewBox="0 0 1000 628">',
       '<rect width="1000" height="628" fill="white"/>']


def label(x, y, s, size=15, color=ink, bold=False):
    svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
               f'font-family="DejaVu Sans" font-weight="{700 if bold else 400}">{s}</text>')


def bar(x, y, w, h, color):
    svg.append(f'<rect x="{x}" y="{y}" width="{w:.3f}" height="{h}" fill="{color}"/>')


label(28, 40, 'Манжета после запуска Chaos', 26, bold=True)
label(28, 69, 'Максимумы трёх повторов   /   60 кадров в секунду   /   2 подшага на кадр', 15, muted)
for x, text, color in [(28,'Штатный Chaos',stock), (240,'Chaos с коррекцией после контакта',reverse)]:
    bar(x, 89, 20, 11, color)
    label(x+28, 100, text, 14)
label(28, 140, 'Начальная форма', 15, bold=True)
label(289, 140, 'Сдвиг за первый кадр, мм', 15, bold=True)
label(650, 140, 'Пик за 6 с, % растяжения', 15, bold=True)
for j, (fixture, title) in enumerate([('free', 'Свободная, без веса'), ('held', 'Верх закреплён, под весом')]):
    y = 171+208*j
    bar(28, y-18, 940, 27, '#eaf2f5')
    label(39, y, title, 14, bold=True)
    for i, (source, name) in enumerate([('uniform','Ровное кольцо 326 мм'), ('ppf','Посадка PPF'),
                                       ('chaos','После 2 с Chaos'), ('settled','PPF, затем 2 с Chaos')]):
        v = y+24+i*42
        label(28, v+16, name, 14)
        for k, (mode, color) in enumerate([('stock',stock), ('reverse',reverse)]):
            part = [r for r in rows if r['case'] == f'{fixture}_{mode}_{source}']
            assert len(part)==3
            for key, x, scale in [('first_frame_max_mm',289,142), ('peak_pct',650,14)]:
                value = max(float(r[key]) for r in part)
                bar(x, v+k*16, scale*value, 10, color)
                label(x+scale*value+7, v+10+k*16, f'{value:.3f}'.replace('.',','), 13, color)
    bar(790, y+14, 1.5, 172, '#c54b29')
label(28, 607, 'Красная линия показывает предел 10%. Сдвиг измерен от стартовой позиции каждой вершины.', 15, muted)
(out/'handoff.svg').write_text('\n'.join(svg+['</svg>','']))
