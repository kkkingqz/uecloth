"""Build an offline index, verify image links, contents and hashes."""
from pathlib import Path
import csv,sys,hashlib,shutil,zipfile
from PIL import Image

summary,measures,d=map(Path,sys.argv[1:])
out=d/'review'
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name in ['comparison.csv','geometry.csv','openings.csv']:shutil.copy(summary/name,out)
shutil.copy(measures,out)
lookup={r['case']:r for r in read(summary/'comparison.csv')}
data=read(summary/'geometry.csv')
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><title>TRP · 8.2 · Раскрытие</title>
<style>
body{margin:2rem auto;width:94%;max-width:1120px;font:17px/1.4 system-ui;color:#193651}
table{width:100%;text-align:center} th{background:white;position:sticky;top:0;padding:7px}
td{padding:4px;background:#f2f6fa} a{display:block;padding:5px;color:#006c61;background:#d9f7ef}
.no{background:#fff0dd;color:#993b17} p{max-width:880px}
</style><h1>TRP · 8.2 &nbsp; Раскрытие одежды</h1>
<p>Нажмите на ячейку для сравнения. Процент показывает, какую долю смещения от прежнего поиска до полной тяги удалось сохранить без пересечений и превышений. Длина покоя одинакова на всех фигурах для каждого размера. Восемь случаев остаются открытыми.</p>
<p>Все мерки указаны в сантиметрах. На рисунках «тело» и «ткань» обозначают число пересекающихся пар треугольников с телом и внутри одежды. Пик 100% соответствует пределу. Значения на экране округлены. Для E в Simon показан дополнительный опыт с зазором 3 мм.</p>
<table><tr><th>Фигура<th>Рост<th>Грудь<th>Плечи<th>Обхват руки<th>Teagan 30<th>Teagan 32<th>Teagan 34<th>Simon 34</tr>"""
for row in read(measures):
    html+='<tr><td>'+row['id']+''.join(f'<td>{float(row[k]):.1f}' for k in ['height','bust','shoulder_span','arm'])
    for key in ['teagan30','teagan32','teagan34','simon34']:
        name=key+'_'+row['id']
        opt=lookup[name]['bounded']
        png=out/(name+'.png')
        with Image.open(png) as image:
            assert image.size==(18+(3 if opt else 2)*648,1462)
            image.verify()
        text='Не найдено'
        if opt:
            f=next(r['f'] for r in data if r['option']==opt and r['case']==name and r['mode']=='bounded')
            text=f'{float(f)*100:.1f}%'
        style='' if opt else 'no'
        html+=f'<td><a class="{style}" href="{png.name}">{text}</a>'
    html+='</tr>'
assert html.count('href=')==80
(out/'index.html').write_text(html+'</table></html>')
(out/'README.txt').write_text(f"""TRP · этап 8.2 · {d.name}
Локальная запись геометрии до отпускания ткани. Игровая сборка не требуется.
Распакуйте каталог. Для проверки выполните в нём sha256sum -c SHA256SUMS.
Откройте index.html. Ожидаются 20 строк и 4 столбца одежды со ссылками на PNG.
Слева дан прежний поиск, в центре полная тяга, справа найденное раскрытие.
При отказе показаны только два исходных положения. Сравните A в Teagan 30,
S и T в Teagan 32, а также E в Simon 34. Отметьте отход горловины, положение
манжет и зазоры на застёжке. Для замечаний укажите фигуру, размер, колонку и вид.
Шаг разметки лекала 5 см. Все кадры статические. Под весом ткань ещё не оседала.
В CSV held означает временную опору, free — её отсутствие. Число в конце
равно зазору в десятых долях миллиметра. Поле ok относится к геометрии старта.
""")
files=sorted(p for p in out.iterdir() if p.name!='SHA256SUMS')
(out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in files))
archive=d/'TRP_8.2_Anny_Linux.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(out.iterdir()):z.write(p,'TRP_8.2/'+p.name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in out.iterdir():assert hashlib.sha256(z.read('TRP_8.2/'+p.name)).hexdigest()==sha(p)
print(archive.name,archive.stat().st_size,sha(archive))
