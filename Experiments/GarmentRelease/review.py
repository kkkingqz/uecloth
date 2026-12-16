"""Offline review by body, size and response mode. All links are local."""
from pathlib import Path
import csv,hashlib,sys,shutil,zipfile,re
from PIL import Image

d,results=map(Path,sys.argv[1:3])
review=d/'review'
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name in ['trials','cases','groups','volume','precompression','depth']:
    shutil.copy(results/(name+'.csv'),review)
measures=Path('Docs/Reports/BodySizePanel/measures_cm.csv')
shutil.copy(measures,review)
data={(r['case'],int(r['mode'])):r for r in read(review/'cases.csv') if r['start']=='bounded'}
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><title>TRP · 8.3 · Посадка</title>
<style>
body{max-width:1180px;width:94%;margin:2rem auto;font:16px/1.5 system-ui;color:#193651}
table{width:100%;text-align:center} th{position:sticky;top:0;background:white;padding:8px}
td{padding:6px;background:#eff4f7} a{display:inline-block;padding:4px;color:#00665c}
a:hover{background:#cff3ed} .no{color:#925332;background:#fff3e8} p{max-width:940px}
</style><h1>TRP · 8.3 &nbsp; После отпускания</h1>
<p>На каждом листе показан первый повтор. Сравните вид спереди и со спины, горловину, манжеты, пройму и низ после пяти секунд под собственным весом. Число под ссылками показывает пик вдавливания в мм на последнем кадре при исходной глубине для старта с раскрытием. Это медиана трёх повторов. Высокое значение само по себе не означает удачную посадку.</p>
<p>«Старт» сопоставляет две исходные формы по результату. В левой колонке каждого такого листа показан раскрытый вариант до отпускания. Для E в Simon 34 есть только раскрытый вариант. «Глубина» и «Сечения» показывают четыре режима на подмножестве из восьми фигур. Мерки указаны в сантиметрах. Пробелы в размерной сетке соответствуют нерешённым примеркам из 8.2.</p>
<table><tr><th>Фигура<th>Рост<th>Грудь<th>Рука<th>Teagan 30<th>Teagan 32<th>Teagan 34<th>Simon 34</tr>"""
for row in read(measures):
    html+='<tr><td>'+row['id']+''.join(f'<td>{float(row[k]):.1f}' for k in ['height','bust','arm'])
    for pattern in ['teagan30','teagan32','teagan34','simon34']:
        k=pattern+'_'+row['id']
        if (k,1) not in data:
            html+='<td class="no">Нет старта'
            continue
        html+=f'<td><a href="{k}.png">Старт</a>'
        if (k,3) in data:
            html+=f'<a href="{k}_depth.png">Глубина</a> <a href="{k}_sections.png">Сечения</a>'
        html+='<br>'+format(float(data[k,1]['indent']),'.2f')+' мм'
    html+='</tr>'
html+='</table></html>'
(review/'index.html').write_text(html)
links=re.findall('href="(.*?)"',html)
assert len(links)==120 and sorted(links)==sorted(p.name for p in review.glob('*.png'))
for name in links:
    with Image.open(review/name) as im:im.verify()
(review/'README.txt').write_text(f"""TRP 8.3 · {d.name}
Локальная проверка на Linux x86-64. Распакуйте архив, перейдите в каталог TRP_8.3.
Выполните sha256sum -c SHA256SUMS и откройте index.html в браузере.
Ожидаются 20 строк фигур и 120 ссылок на изображения, включая 24 сравнения глубины
и 24 листа сечений. Запуск игры не требуется. Это запись геометрии из UnrealEditor.
Рекомендуем начать с A в Teagan 30, 32 и 34. Для сравнения крайних пропорций
посмотрите S и T в 34, затем E в Simon 34. Отметьте силуэт, складки, просветы
между точками застёжки, врезание краёв и положение манжеты. В отзыве укажите
фигуру, вещь, колонку и участок. Указанная глубина прокола измеряется по выборке.
Связь таблиц с изображениями описана в отчёте 8.3. В таблицах mode 0 — жёсткое
тело, 1 — T1, 2 — увеличенный лимит, 3 — увеличенные лимит и отклик.
""")
files=sorted(p for p in review.iterdir() if p.name!='SHA256SUMS')
(review/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in files))
archive=d/'TRP_8.3_Anny_Linux.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(review.iterdir()):z.write(p,'TRP_8.3/'+p.name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in review.iterdir():assert hashlib.sha256(z.read('TRP_8.3/'+p.name)).hexdigest()==sha(p)
print(archive.name,archive.stat().st_size,sha(archive))
