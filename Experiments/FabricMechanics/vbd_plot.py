"""Fast bend on the original clock. Rows show presence, not pair counts."""
from pathlib import Path
import sys
import numpy as np

out = Path(sys.argv[1])
ink, muted, blue, red, green = '#122b42', '#47637b', '#2469a7', '#bd393c', '#007865'
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="980" height="636" viewBox="0 0 980 636">',
       '<rect width="980" height="636" fill="#ffffff"/>']


def text(x, y, label, size=15, color=ink, weight=400, anchor='start'):
    svg.append(f'<text x="{x}" y="{y}" font-family="DejaVu Sans" font-size="{size}" '
               f'fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{label}</text>')


def rect(x, y, w, h, fill):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')


text(30, 39, 'B03 · Что происходит за секунду быстрого сгиба', 25, ink, 700)
text(30, 68, 'Anny A   /   узкий рукав   /   Newton VBD   /   RTX 3060', 15, muted)
left, width = 316, 624
for x, color, label in [(30, '#c16d00', 'После движения руки'), (316, red, 'После расчёта ткани'),
                        (595, '#dde9ee', 'Пересечений нет')]:
    rect(x, 94, 18, 11, color)
    text(x+26, 105, label, 14)
for i, (name, title) in enumerate([('legacy-240','Две сетки · 240 Гц'), ('legacy-burst','Две сетки · 240 → 480 Гц'),
        ('full_log-240','Поверхность + барьер · 240 Гц'), ('dat_log-240','То же с DAT · 240 Гц'),
        ('full_log-480','Поверхность + барьер · 480 Гц')]):
    hits = np.loadtxt(out/'main'/(name+'.txt'), dtype=int)
    hz = 240 if name.endswith('240') else 480
    start = 960 if name.endswith('burst') else 4*hz
    t = np.arange(1, hz+1)/hz
    if name.endswith('burst'):
        t = np.r_[np.arange(1,441)/480, 55/60+np.arange(1,21)/240]
    y = 127+i*40
    text(30, y+17, title, 14)
    for channel, col in enumerate(['#c16d00', red]):
        rect(left, y+channel*13, width, 11, '#dde9ee')
        on = hits[start+1:start+len(t)+1, channel] > 0
        boundaries = np.flatnonzero(np.diff(np.r_[False, on, False]))
        for a, b in boundaries.reshape(-1, 2):
            u, v = np.r_[0,t][[a,b]]*width
            rect(left+u, y+channel*13, v-u, 11, col)
text(30, 371, 'Момент реакции всей опоры относительно оси локтя, Н·м', 18, ink, 700)
for i in (0,2,4,6):
    rect(left, 398+21*i, width, 1, '#dce6ec')
    text(left-12, 403+i*21, str(-i), 14, muted, anchor='end')
for i in range(6):
    x = left+width*i/5
    for y in (339, 574):
        text(x, y, f'{4+i/5:.1f} с'.replace('.',','), 13, muted, anchor='middle')
for j, (hz, col) in enumerate([(240, blue), (480, green)]):
    y = np.load(out/'main'/f'full_log-{hz}.npy')[4*hz:5*hz+1, 10]
    xy = ' '.join(f'{left+width*i/hz:.2f},{398-v*21:.2f}' for i,v in enumerate(y))
    dash = 'stroke-dasharray="5 4"' if j else ''
    svg.append(f'<polyline points="{xy}" fill="none" stroke="{col}" stroke-width="2.3" {dash}/>')
    text(30, 437+31*j, f'Барьер без DAT · {hz} Гц', 15, col, 700)
text(30, 613, 'Показана реакция на заданное движение. Рука не меняет траекторию под действием ткани.', 15, muted)
(out/'vbd.svg').write_text('\n'.join(svg+['</svg>','']))
