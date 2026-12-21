"""Plot measurements from matched skeletal tracks, using a common scale per panel."""
from pathlib import Path
import sys
import numpy as np
from StrapTransfer.results import read,col

def plot(root):
    cases=[('standard','Исходный','#b14423'),('guard','Ограничитель','#007568'),
           ('confirm','Повтор','#6158ac')]
    data=[]
    for mode,_,_ in cases:
        rows=read(root/mode/'W09_W21_joined/measure.csv')
        trace=[r for r in rows if r['stage']=='display']
        assert len(trace)==390
        data.append((col(trace,'limit')[36:],col(trace,'front_slip')[36:]-float(trace[35]['front_slip']),
                     col(trace,'outer_self')[36:]))
    buf=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 640" font-family="sans-serif" fill="#20364f">',
         '<rect width="1100" height="640" rx="8" fill="#f5f8fc"/>']
    def label(x,y,s,size=15,color='#20364f',anchor='start'):
        buf.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}">{s}</text>')
    def x(t):
        return 78+(t-36)*2.8
    label(30,37,'Майка поверх топа  ·  Anny B, размер L',23)
    for j,(_,name,color) in enumerate(cases):
        a=570+j*174
        buf.append(f'<path d="M{a} 29h20" stroke="{color}" stroke-width="3"/>')
        label(a+26,34,name,15,color)
    steps=[36,90,144,198,252,270,300,390]
    for i,phase in enumerate(['Руки вверх','Наклон','Возврат','Присед','Вверх','Поворот','Покой']):
        label(x((steps[i]+steps[i+1])/2),83,phase,13,anchor='middle')
    for j,(title,lo,hi,ticks) in enumerate([
            ('Максимум растяжения относительно предела материала',.90,1.5,[1,1.2,1.4]),
            ('Подол спереди относительно кожи, мм',-40,100,[-40,0,40,80]),
            ('Пары пересекающихся треугольников майки',0,1.1*max(max(d[2]) for d in data),None)]):
        y=130+164*j
        label(30,y-15,title,16)
        def pos(v):
            return y+116*(hi-v)/(hi-lo)
        if ticks is None:
            ticks=[0,int(hi*.45),int(hi*.9)]
        for tick in steps:
            buf.append(f'<path d="M{x(tick):.1f} {y}v116" stroke="#d0dae5"/>')
        for tick in ticks:
            stroke='#8399b3' if tick in (0,1) else '#d0dae5'
            label(64,pos(tick)+5,str(tick).replace('.',','),13,anchor='end')
            buf.append(f'<path d="M78 {pos(tick):.1f}h991" stroke="{stroke}"/>')
        for (_,_,color),row in zip(cases,data):
            assert min(row[j])>=lo and max(row[j])<=hi,(j,min(row[j]),max(row[j]))
            points=' '.join(f'{x(t+36):.1f},{pos(v):.1f}' for t,v in enumerate(row[j]))
            buf.append(f'<polyline points="{points}" stroke="{color}" stroke-width="2" opacity=".85" fill="none"/>')
    for t in steps[:-1]+[389]:
        label(x(t),598,t,14,anchor='middle')
    label(78,624,'Шаг UE  ·  60 шагов в секунду  ·  движение без сброса между участками',14)
    (root/'route.svg').write_text('\n'.join(buf+['</svg>\n']))

if __name__=='__main__':
    plot(Path(sys.argv[1]))
