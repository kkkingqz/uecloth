"""Local HTML with aligned trial timelines and measured sleeve displacements."""
import csv,sys
from html import escape
from pathlib import Path

root,prior=map(Path,sys.argv[1:])
def read(path):
    with path.open() as f:return list(csv.DictReader(f))
records=read(root/'loaded.csv')
fixed=read(root/'fixed.csv')
old={r['name']:r for r in read(prior/'timing.csv')}
print("""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TRP · Полная нагрузка</title>
<style>
body{margin:3vw auto;padding:0 16px;max-width:1120px;background:#112129;color:#ebf0eb;font:16px/1.5 system-ui}
h1,h2{line-height:1.15}h1{font-size:clamp(28px,4vw,50px)}h2{margin-top:2em}p{max-width:78ch;color:#bfced4}
table{width:100%;border-collapse:collapse;white-space:nowrap;font-variant-numeric:tabular-nums}
td,th{padding:6px 12px 6px 0;text-align:right;border-bottom:1px solid #32424b}
th{color:#acccd1;font-size:13px}td:first-child,th:first-child{text-align:left}
td.bar{width:50%;min-width:280px}section{overflow-x:auto}
summary{cursor:pointer;color:#8ae1d2;padding:14px 0}tr:hover{background:#1a343d}
.track{height:14px;background:#344955;position:relative;border-radius:2px}
.track>*{position:absolute;top:0;bottom:0;background:#69cabb;left:0}
.track b{width:1px;background:#eef4f3;top:-4px;bottom:-4px}.track em{background:#ffb14b}
.track strong{width:4px;background:#ff7187}span{color:#ffb14b}i{color:#ff8597;font-style:normal}
svg{display:block}footer{margin:40px 0;color:#b5c8d1}
</style>
<h1>Кофта под полным весом</h1>
<p>От шага 0 до 110. Белые линии отмечают конец затяжки на шаге 60 и полный вес на шаге 90.
Бирюзовый участок показывает сохранённые шаги до первой ошибки, <span>оранжевый</span> идёт от первой ошибки до конца записи, <i>красная отметка</i> указывает отклонённый шаг. Серым отмечено отсутствие измерений.</p>
<p>Ошибка означает прокол, самопересечение ткани, новую пару самопересечений кожи или превышение предельной длины. В столбцах справа указано число состояний с пересечениями. Варианты E с исходным кроем проверялись только до шага 90.</p>""")
names=dict(Hold='Покой',Move='Обычная запись',Bend='Наклон',Turn='Поворот',Elbow='Локоть',
           Original='Исходный',Untangle='Распутывание',Soft='Плавный изгиб')
for group,keys in [('Спортивная кофта · A и C',['Hold','Move','Bend','Turn','Elbow']),
                   ('Прибавка по обхвату',['Girth']),('Изменение верха и рукавов с прибавкой',['Shape']),
                   ('Пройма · E',['Original','Untangle','Soft'])]:
    print(f'<details open><summary>{group}</summary><section><table><tr><th>Фигура и опыт</th><th>Шаги 0–110</th><th>Последний</th><th>Прокол</th><th>Ткань</th><th>Кожа</th></tr>')
    for r in sorted(records,key=lambda r:r['case']):
        key,b,w,fabric=r['case'].split('-')
        if key not in keys:continue
        label=names.get(key,w+' · '+dict(woven='2/2',cotton='15/10',stretch='30/20',sport='60/40',length10='60/10')[fabric])
        end=min(int(r['last']),110)
        start=int(r['first_any'] or end)
        print(f'<tr><td>{b} · {label}</td><td class="bar"><div class="track" title="{escape(r["case"])}"><div style="width:{end/1.1}%"></div>')
        if r['first_any'] and start<=110:print(f'<em style="left:{start/1.1}%;width:{(end-start)/1.1}%;min-width:2px"></em>')
        for t in [60,90]:print(f'<b style="left:{t/1.1}%"></b>')
        if r['stop'] and int(r['stop'])<=110:print(f'<strong style="left:{int(r["stop"])/1.1}%"></strong>')
        print('</div></td>'+''.join(f'<td>{r[k]}</td>' for k in ['last','cross_frames','fold_frames','new_skin'])+'</tr>')
    print('</table></section></details>')
print("""<p>У изменённых выкроек после фигуры указаны масштаб ширины в процентах и допустимое растяжение поперёк и вдоль. Контроль без ограничителя длины разобран в отчёте.</p>
<h2>Быстрый сгиб · отдельный рукав</h2><p>Сдвиг относительно кожи в миллиметрах. Положительный знак означает движение к локтю. <span>Шаг по кадру</span> и <b style="color:#69cabb">шаг 1/60 с</b> сравниваются на одном интервале движения. Вертикальная линия обозначает ноль.</p>
<section><table><tr><th>Рукав</th><th>Кадр</th><th>Сдвиг, мм</th><th>По кадру</th><th>1/60 с</th><th>Проколы при 1/60 с</th></tr>""")
for r in fixed:
    name=r['name']
    a,b=float(old[name]['fast_mm']),float(r['fast_mm'])
    tag,frame=name.split('-')
    frame=frame[3:]+' Гц' if frame.startswith('FPS') else frame[5:]+' мс'
    print('<tr><td>'+('Узкий' if tag=='close' else 'Свободный')+f'</td><td>{frame}</td><td><svg width="320" height="21" viewBox="0 0 320 21">')
    for val,y,color in [(a,1,'#ffb14b'),(b,12,'#69cabb')]:
        assert -2<val<10
        print(f'<rect x="{54+26*min(0,val)}" y="{y}" width="{26*abs(val)}" height="8" fill="{color}"/>')
    print(f'<path d="M54 0V21" stroke="white"/></svg></td><td>{a:+.2f}</td><td>{b:+.2f}</td><td>{r["cross"]} / {r["frames"]}</td></tr>')
print('</table></section><footer>Локальный расчёт UE 5.9.0 без графики · 15 декабря 2026 г.</footer></html>')
