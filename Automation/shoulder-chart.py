"""Small offline plots of accepted steps only, no external resources."""
import csv,sys
from pathlib import Path
root=Path(sys.argv[1])
rows=list(csv.DictReader((root/'timeline.csv').open()))
data={}
for r in rows:data.setdefault(r['case'],[]).append(r)
print("""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>TRP · Опора на плечах</title>
<style>
body{max-width:1120px;margin:3em auto;padding:0 20px;background:#101e28;color:#e9f1f3;font:16px/1.5 system-ui}
h1,h2{line-height:1.2}p{max-width:80ch;color:#b9ccd5}summary{cursor:pointer;font-weight:600;padding:14px 0}
div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(440px,100%),1fr));gap:16px}
svg{width:100%;background:#182d39;border-radius:12px}text{fill:#c7dce2;font-size:13px}
span{display:inline-block;padding:4px 24px 4px 0}aside{position:sticky;top:0;background:#101e28;padding:8px 0}
</style><h1>Кофта на плечах под полным весом</h1>
<p>Спортивная кофта 80 см на двух фигурах в покое. До шага 90 нарастает вес. Точки в конце линий показывают последние принятые состояния. Чем ниже линия опускания на графике, тем меньше смещение вниз. Все расстояния отсчитываются от шага 60.</p>""")
modes=[('','Без опоры','#eef2ee'),('Release','Временная фиксация','#ef9b8d'),('Slide','Скольжение шва','#fbce6d'),('Area','По площади','#48d8c6')]
print('<aside>'+''.join(f'<span style="color:{c}">━ {label}</span>' for _,label,c in modes)+'</aside>')
def plot(b,series,field,title):
    charts=[]
    for key,label,color in modes:
        name=('Shoulder'+series+key if key else 'Hold')+f'-{b}-100-sport'
        charts.append((label,color,[(int(r['tick']),float(r[field])) for r in data[name]]))
    top=max(1,max(y for _,_,v in charts for _,y in v))
    step=5 if field=='drop_mm' else 500
    bound=step*max(1,int((top+step-1.e-6)//step))
    end=max(105,max(v[-1][0] for _,_,v in charts))
    def x(t):return 55+423*(t-60)/(end-60)
    def y(val):return 225-174*val/bound
    print(f'<svg viewBox="0 0 510 270" role="img" aria-label="{b} · {title}"><text x="20" y="27" style="font-size:16px">{b} · {title}</text>')
    for val in range(0,bound+1,step):
        print(f'<path stroke="#39515d" d="M55 {y(val)}H478"/><text x="48" text-anchor="end" y="{y(val)+4}">{val}</text>')
    for tick in range(60,end+1,5):
        print(f'<text x="{x(tick)}" y="248" text-anchor="middle">{tick}</text>')
    print(f'<path stroke="#b5cdd5" stroke-dasharray="4 5" d="M{x(90)} 43V225"/>')
    for label,color,points in charts:
        line=' '.join(f'{x(t):.2f},{y(v):.2f}' for t,v in points)
        t,v=points[-1]
        print(f'<polyline points="{line}" stroke="{color}" stroke-width="2.3" fill="none"><title>{label}</title></polyline>')
        print(f'<circle cx="{x(t)}" cy="{y(v)}" r="4" fill="{color}"><title>{label} · шаг {t} · {v:.2f}</title></circle>')
    print('</svg>')
for series,title,opened in [('Joint','Опора при каждой коррекции · зазор 6 мм','open'),('','Опора до коррекции · зазор 4 мм','')]:
    print(f'<details {opened}><summary>{title}</summary><div>')
    for key,metric in [('drop_mm','Опускание плечевых точек, мм'),('before_over','Рёбра сверх предела до коррекции')]:
        for body in 'AC':plot(body,series,key,metric)
    print('</div></details>')
print('<p>Указанный зазор применяется к скольжению и опоре по площади. Нижние графики показывают число рёбер из 15 630 до дополнительной коррекции. В принятых состояниях после неё превышений не было. Полный протокол и сравнение с началом сгиба приведены в отчёте.</p></html>')
