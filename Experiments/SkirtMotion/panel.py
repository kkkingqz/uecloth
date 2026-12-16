"""Static result matrix. A fitted starting shape never implies a working gait."""
import sys,csv,json
from pathlib import Path
from summary import read
src,out=map(Path,sys.argv[1:])
rows=read(src,'placement')
grid={(r['figure'],r['style'],int(r['size']),r['material']):r for r in rows}
assert len(grid)==480
runs={r['key']:r for r in read(src,'overview') if r['mode']=='free'}
shapes=read(Path('Docs/Reports/BodySizePanel'),'measures_cm')
html=['''<!doctype html><html lang="ru"><meta charset="utf-8"><title>Юбки · 480 сочетаний</title>
<style>
body{background:#102335;color:#edf4f7;font:15px system-ui;margin:2rem auto;padding:1rem;max-width:1460px}
a{color:#8be6cc}h1{font-size:22px}p{line-height:1.6}
table{width:100%;min-width:1150px;table-layout:fixed;border-spacing:2px}
th,td{padding:0;text-align:center;font-size:13px}
button{border:0;cursor:pointer;border-radius:3px;width:100%;background:#80d4c1;color:#0c2736;height:27px}
button:hover,button:focus{outline:2px solid white}.miss{background:#ffc487}section{overflow:auto}
article{background:#223d52;min-height:48px;border-radius:5px;padding:12px;line-height:1.55}
</style>
<a href="index.html">← Движение и посадка</a><h1>Юбки · 20 фигур × 2 фасона × 3 размера × 4 материала</h1>
<p>Зелёный — допустимое стартовое положение найдено. Жёлтый — поиск его не подтвердил.
Число — максимальное отношение растяжения к пределу в процентах. Звёздочка отмечает динамику без опоры.
Нажмите на ячейку, чтобы посмотреть подробности. В заголовках даны пределы поперёк и вдоль основы.</p>
<article id="detail"></article><section><table><thead><tr><th rowspan="2">Anny</th>''']
profiles=['woven','cotton','stretch','sport']
for cut in ('Узкая','Клёш'):
    for size in (70,76,82):html.append(f'<th colspan="4">{cut} {size}</th>')
html.append('</tr><tr>'+''.join('<th>'+h+'</th>' for h in ['2/2','15/10','30/20','60/40']*6)+'</tr></thead><tbody>')
data=[]
for s in shapes:
    k=s['id']
    html.append('<tr><th>'+k+'</th>')
    for style in ('narrow','flare'):
        for size in (70,76,82):
            for name in profiles:
                a=grid[k,style,size,name]
                cut='Узкая' if style=='narrow' else 'Клёш'
                color='ok' if a['ok']=='1' else 'miss'
                r=runs.get(a['key']) if name=='stretch' else None
                text=f"{float(a['peak'])*100:.1f}".replace('.',',')+('*' if r else '')
                html.append(f'<td><button class="{color}" onclick="detail({len(data)})">{text}</button></td>')
                line=f"{k} · талия {float(s['waist']):.1f} см · бёдра {float(s['hips']):.1f} см · {cut} {size} · {name}. "
                line+=('Старт найден. ' if color=='ok' else 'Размещение не подтверждено. ')
                line+=f"Пар пересечений на старте {a['pairs']}. "
                if r:line+=f"Без опоры в конце верх ниже колен в {float(r['below_knee']):.0f} из 3. Медианный спуск {float(r['slip_end_mm']):.1f} мм."
                else:line+='Нет проверки движения для этого сочетания.'
                data.append(line)
html.append('''</tbody></table></section><p>Верхняя кромка 70, 76 или 82 см по лекалам. Длина 54 см.
Упавшая юбка может достичь ограничения перемещения частиц 150 см. Пола в расчёте нет.
<a href="tables/placement.csv">Таблица размещения</a> · <a href="tables/overview.csv">Результаты движения</a></p>
<script>const entries='''+json.dumps(data,ensure_ascii=False)+''';function detail(i){document.getElementById('detail').textContent=entries[i]}detail(2)</script></html>''')
out.write_text('\n'.join(html))
