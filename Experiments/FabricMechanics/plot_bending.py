"""Measured YZ projections. Rows across the width stay separate."""
from pathlib import Path
import sys

from measure import read


root = Path(sys.argv[1])
print('<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="900" viewBox="0 0 1100 900">')
print('<rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" fill="#172f44">')


def text(x,y,label,size=16,anchor='middle'):
    print(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{label}</text>')


text(30,39,'Как меняется складка при одинаковом сжатии',26,'start')
text(30,71,'Полоса 60 × 240 мм   ·   Расстояние между краями 180 мм   ·   Вид сбоку в одном масштабе',18,'start')
columns = [('normal','Изгиб 0,25','#125494'),('switch','Переключение 0,25 → 0,75','#066856'),
           ('stiff','Изгиб 0,75','#a4480e')]
rows = [('crush',15,75,'Первый цикл'),('crush',15,255,'Второй цикл'),
        ('crush',10,75,'Первый цикл'),('plates',15,75,'В зазоре 50 мм')]
for j,(kind,pitch,frame,title) in enumerate(rows):
    y = 204+182*j
    text(22,y-21,title,16,'start')
    text(22,y+4,f'Сетка {pitch} мм',15,'start')
    text(22,y+28,f'Кадр {frame}',15,'start')
    for i,(profile,label,color) in enumerate(columns):
        left = 172+308*i
        if not j:
            text(left+133,111,label,18)
        file = root/f'{kind}_{profile}_{pitch}mm_s0{60//pitch}_slash_+0.05.sample'
        cfg, x, _, _, _, _, _, _, states = read(file,0)
        n = cfg['columns']
        grid = ((states[frame-1,1]-x[0])*10).reshape(-1,n,3)
        scale = 1.45
        if kind=='plates':
            for dy in (-25,25):
                print(f'<path d="M{left} {y+dy*scale}h261" stroke="#707783" stroke-width="3"/>')
        print(f'<path d="M{left} {y}h261" stroke="#8896a7" stroke-dasharray="4 4"/>')
        for q in range(n):
            weight,opacity = (3,1) if q==n//2 else (1.1,.45)
            points = ' '.join(f'{left-scale*z:.2f},{y-scale*v:.2f}' for _,v,z in grid[:,q])
            print(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-opacity="{opacity}" stroke-width="{weight}"/>')
        for x0 in (left,left+261):
            print(f'<circle cx="{x0}" cy="{y}" r="4" fill="#172f44"/>')
text(24,869,'Жирная линия проходит по середине полосы. Тонкие линии показывают остальные продольные ряды.',16,'start')
print('</g></svg>')
