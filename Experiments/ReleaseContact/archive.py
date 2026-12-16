"""Portable review of static recorded solver output, no game binaries."""
from pathlib import Path
import hashlib,sys,zipfile,shutil
out,report=map(Path,sys.argv[1:])
d=out/'review'
sheets=sorted(d.glob('*.png'))
assert len(sheets)==17
name='TRP_8.3_contact_'+out.name.split('Z_')[0]+'Z'
for p in report.glob('*.csv'):shutil.copy(p,d)
(d/'README.txt').write_text(f'''{name}
Linux x86-64 · UE 5.9.0 из исходников · статические записи · 16 декабря 2026 UTC

Распакуйте архив. В каталоге с этим файлом выполните sha256sum -c SHA256SUMS.
Ожидается OK для всех файлов. Откройте index.html в браузере без сети.
PNG открываются отдельно в полном разрешении. Игра и редактор не нужны.

Начните с teagan32_A_search и teagan32_A_bounded. Сравните манжеты, проймы и высоту низа.
Сетка имеет шаг 5 см. Увеличьте изображение до 100%. В каждой колонке одна и та же камера.
Для размеров 30, 32, 34 на A проследите, как меняется прилегание к корпусу.
На Simon 34 оцените также складки у застёжки. В Teagan 30 L слева старт со сжатой кожей.
На остальных листах сравнения подшагов слева 2 подшага. Далее 4, 8 и 8 с сигналом только по утку.
Листы shapes сравнивают одну выкройку на разных фигурах. В столбцах L и E отличаются и старты.
Листы wrist сравнивают поиск, раскрытие и удержание края до отпускания. Здесь везде 8 подшагов.
При наличии пар пометка <0.01 мм означает, что проба в точках не обнаружила большей глубины.
Ожидается меньше провисания на 4 и 8 подшагах. Складки и проколы возможны.
Число пар с телом и самопересечений ткани указано отдельно. Это первый повтор.
Результаты могут отличаться от медиан трёх повторов. Движение и освещение игры здесь не проверяются.

Для замечания укажите имя листа, колонку, вид и место дефекта. Отдельно отметьте,
влияет ли он на общий силуэт или заметен только при увеличении.
''')
links=[]
for p in sheets:
    pattern,figure,mode=p.stem.split('_')
    label=pattern.title()+' · '+figure+' · '+{'search':'поиск','bounded':'раскрытие','compressed':'сжатый старт','shapes':'разные фигуры','wrist':'манжета'}[mode]
    links.append(f'<h2>{label}</h2><a href="{p.name}"><img loading="lazy" src="{p.name}" alt="{label}"></a>')
(d/'index.html').write_text('''<!doctype html><html lang="ru"><meta charset="utf-8"><title>TRP · Посадка</title>
<style>body{font:18px system-ui;background:#eef2f6;color:#193651;max-width:1600px;margin:auto;padding:2rem}img{width:100%}h2{margin-top:3rem}</style>
<h1>8.3 · Посадка после отпускания</h1><p>Первый повтор в UE 5.9.0. Откройте лист для увеличения. <a href="README.txt">Порядок проверки</a></p>'''+''.join(links)+'</html>')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
files=sorted(p for p in d.iterdir() if p.name!='SHA256SUMS')
(d/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in files))
archive=out/(name+'.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in [*files,d/'SHA256SUMS']:z.write(p,name+'/'+p.name)
with zipfile.ZipFile(archive) as z:assert z.testzip() is None
print(archive,sha(archive))
