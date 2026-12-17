"""Actual steps and delivered frame poses in the same cuff run."""
from pathlib import Path
import sys
import numpy as np
import cloth_exchange as ex
from ppf_analysis import video


def plot(out):
    folder = out/'cases/lift'
    a = dict(np.load(folder/'input.npz'))
    raw = np.fromfile(folder/'session/bin/vert.bin','<f8').reshape(-1,3)
    order = np.linalg.norm(raw[:,None]-a['start'],axis=2).argmin(axis=1).argsort()
    tv,v = video(folder/'driver',order)
    frame = ex.deformation(v,a['tri'],a['uv'])[0].max(1)*100
    m = np.load(folder/'metrics.npz')
    steps = m['t']
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="765" viewBox="0 0 1120 765">',
         '<rect width="1120" height="765" fill="#f8fafc"/>',
         '<g text-anchor="middle" fill="#172f48" font-family="DejaVu Sans,sans-serif">']
    blue,teal,red = '#4367a3','#007b6f','#bd4f26'

    def text(x,y,label,size=15):
        s.append(f'<text x="{x}" y="{y}" font-size="{size}">{label}</text>')

    def axes(x,y,width,height,xt,yt,title):
        text(x+width/2,y-height-24,title,18)
        def u(t):
            return x+width*(t-xt[0])/(xt[-1]-xt[0])
        def w(value):
            return y-height*(value-yt[0])/(yt[-1]-yt[0])
        for t in xt:
            s.append(f'<path d="M{u(t)} {y} v-{height}" stroke="#d1dce5"/>')
            text(u(t),y+21,f'{t:g} с'.replace('.',','),13)
        for value in yt:
            line = 'stroke="#ba582c" stroke-dasharray="4 4"' if height==222 and value==10 else 'stroke="#d1dce5"'
            s.append(f'<path d="M{x} {w(value)} h{width}" {line}/>')
            text(x-29,w(value)+5,f'{value:g}'.replace('.',','),13)
        def curve(t,data,color,mark=False):
            take = (t>=xt[0]) & (t<=xt[-1])
            pts = list(zip(u(t[take]),w(data[take])))
            path = ' '.join(f'{i:.2f},{j:.2f}' for i,j in pts)
            s.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="2"/>')
            if mark:
                for i,j in pts:
                    s.append(f'<circle cx="{i:.2f}" cy="{j:.2f}" r="3.6" fill="{color}"/>')
        return curve

    text(560,40,'01.8.3   •   Подъём манжеты на опоре 300 мм',25)
    text(560,76,'Заданный ход верха',16)
    for x,label,color in [(194,'Принятые шаги PPF',teal),(850,'Выходные кадры PPF',red)]:
        text(x+58,76,label,16)
        s.append(f'<path d="M{x-72} 71 h28" stroke="{color}" stroke-width="4"/>')
    s.append(f'<path d="M429 71 h28" stroke="{blue}" stroke-width="4"/>')
    xt = [0,.5,1,1.5,2]
    curve = axes(78,348,450,195,xt,[0,10,20,30,40,50],'Подъём верхнего и нижнего края, мм')
    curve(steps,np.clip((steps-.25)/.75,0.,1.)*50,blue)
    curve(steps,m['edge_mm'],teal)
    curve = axes(622,348,450,195,xt,[4,4.05,4.1,4.15],'Минимальный зазор до поверхности, мм')
    curve(steps,m['gap_mm'],teal)
    curve = axes(78,660,994,222,[.98,.99,1.,1.01,1.02],[9.5,9.6,9.7,9.8,9.9,10,10.1],
                 'Главное удлинение при остановке захвата, %')
    curve(steps,m['peak_pct'],teal,True)
    curve(tv,frame,red,True)
    text(560,732,'Один расчёт. На выходном кадре в 1,00 с превышены 10%. На соседних шагах превышения нет.',16)
    (out/'ppf.svg').write_text('\n'.join(s+['</g></svg>','']))


if __name__=='__main__':
    plot(Path(sys.argv[1]))
