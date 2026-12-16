"""One cell per body, pattern and stretch profile, with a link to the recorded comparisons."""
from pathlib import Path
import csv,sys,json
src,out=map(Path,sys.argv[1:3])
rows=list(csv.DictReader((src/'panel.csv').open()))
assert len(rows)==320
grid={(r['figure'],r['style']+r['size'],r['material']):r for r in rows}
styles=['teagan30','teagan32','teagan34','simon34']
fabrics=['woven','cotton','stretch','sport']
shapes=list(csv.DictReader(Path('Docs/Reports/BodySizePanel/measures_cm.csv').open()))
assert len(shapes)==20
h=['''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TRP 8.7 · 320 примерок</title>
<style>
body{font:15px system-ui;color:#e4edf6;background:#102335;margin:2vh auto;padding:12px;max-width:1280px}
h1{font-size:22px}a{color:#8ae6cf}small,p{color:#c7d6e5}
table{border-spacing:3px;table-layout:fixed;width:100%;min-width:930px}
td,th{background:#203a50;padding:4px;border-radius:4px;text-align:center}td{padding:0}
button{border:0;border-radius:4px;font:inherit;width:100%;height:26px;color:#102335;font-weight:600;cursor:pointer}
button:hover,button:focus{outline:2px solid #fff}.ok{background:#76ddc8}.dry{background:#ffc585}
section{overflow:auto}article{padding:12px;background:#203a50;border-radius:8px;min-height:48px}
</style>
<a href="index.html">← К сравнению движения</a><h1>Начальная посадка · 20 фигур × 4 изделия × 4 материала</h1>
<p>Выберите ячейку. Бирюзовый цвет означает найденное размещение в одном общем режиме, жёлтый — неопределённость. Число показывает максимальное отношение к лимиту ткани в процентах. Звёздочка отмечает наличие расчётов движения.</p>
<article id="detail" aria-live="polite"></article>
<section><table><thead><tr><th rowspan="2">Фигура</th>''']
for title in ['Teagan 30','Teagan 32','Teagan 34','Simon 34']:
    h.append('<th colspan="4">'+title+'</th>')
h.append('</tr><tr>'+''.join('<th>'+f+'</th>' for f in fabrics*4)+'</tr></thead><tbody>')
data=[]
for shape in shapes:
    k=shape['id']
    h.append('<tr><th>'+k+'</th>')
    for st in styles:
        for mat in fabrics:
            r=grid[k,st,mat]
            color='ok' if r['held44']=='1' else 'dry'
            star='*' if int(r['motion_86_count'])+int(r['combined_count']) else ''
            text=f"{float(r['ratio'])*100:.1f}".replace('.',',')+star
            h.append(f'<td><button class="{color}" onclick="detail({len(data)})">{text}</button></td>')
            name=r['style'].capitalize()+' '+r['size']
            fit='Размещение найдено.' if color=='ok' else 'Поиск не дал подтверждённого размещения.'
            line=f"Фигура {k} · {name} · {mat} · {fit} Пар пересечений на старте {r['pairs']}. "
            if r['release_count']!='0':
                line+=f"После статического отпускания в 8.3 пересечения с телом в {r['release_body']} из {r['release_count']}. "
            if r['motion_86_count']!='0':
                line+=f"В движении 8.6 пик по медиане {float(r['motion_86_peak_mm']):.2f} мм. "
            if r['combined_count']!='0':
                line+=f"В 8.7 у локтя обнаружены пересечения в {r['combined_elbow']} из {r['combined_count']}. На последнем кадре с телом в {r['last_body']} из {r['combined_count']}."
            if not star:line+='Нет расчёта движения в этих сериях.'
            data.append(line)
    h.append('</tr>')
h.append('''</tbody></table></section>
<p>Допустимое удлинение поперёк и вдоль основы, соответственно. Woven 2 / 2%, cotton 15 / 10%, stretch 30 / 20%, sport 60 / 40%. Это параметры поиска, без физической калибровки ткани. Округление числа в ячейке не влияет на цвет.</p>
<script>const entries='''+json.dumps(data,ensure_ascii=False)+''';function detail(i){document.getElementById('detail').textContent=entries[i]}detail(5)</script></html>''')
out.write_text('\n'.join(h))
