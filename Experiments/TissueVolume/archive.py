"""Offline review of recorded states. No game binaries."""
from pathlib import Path
import hashlib,sys,zipfile,shutil
out,report=map(Path,sys.argv[1:])
d=out/'review'
sheets=sorted(d.glob('*.png'))
assert len(sheets)==26
name='TRP_8.4_'+out.name.split('Z_')[0]+'Z'
for p in report.glob('*.csv'):shutil.copy(p,d)
(d/'README.txt').write_text(f'''{name}
Linux x86-64 · UE 5.9.0 из исходников · 16 декабря 2026 UTC

Откройте распакованный каталог и выполните sha256sum -c SHA256SUMS.
Ожидается OK для всех файлов. Откройте index.html в браузере без сети.
Редактор и игра не требуются. Для увеличения нажмите на изображение.

Начните с band_A_1. На тёмной линии T1 есть только вдавливание. На бирюзовой T2
и оранжевой направленной появляются выступы. Посмотрите, как далеко они от края
выделенной полосы. По горизонтали и вертикали разные масштабы. band_A_3 показывает
ту же нагрузку при удвоенной глубине и отклике. Это отдельные проверки без одежды.

Для одежды начните с Teagan 32 A. Сравните силуэт, складки на спине, манжеты,
рукав и видимые проколы. Карта под каждым листом соответствует тому же первому
повтору. Синий цвет означает вдавливание, оранжевый — выступ. Посмотрите,
не распадается ли выступ на отдельные пятна. Цвет насыщается при 2 мм.
Пунктир отмечает нижний край вещи. Часть кожи может быть вне зоны измерения.
Перейдите к Teagan 30 A при обычной и удвоенной глубине, затем к H, T и Simon.

Для замечаний укажите имя листа, вариант и участок. Все виды на кадре 330
после 0,5 с нарастания или отпускания и 5 с выдержки. Движение здесь не проверяется.
Значения на рисунках для конкретного повтора могут отличаться от медиан в таблицах.
''')
parts=[]
def picture(p):return f'<a href="{p.name}"><img loading="lazy" src="{p.name}" alt="{p.stem}"></a>'
for p in sorted(d.glob('cloth*.png')):
    _,garment,body,level=p.stem.split('_')
    parts.append(f'<h2>{garment.title()} · Anny {body} · '+('обычный ход' if level=='1' else 'двойной ход')+'</h2>')
    parts.extend([picture(p),picture(d/p.name.replace('cloth_','hem_'))])
html='''<!doctype html><html lang="ru"><meta charset="utf-8"><title>TRP · Выдавливание объёма</title>
<style>body{font:18px system-ui;background:#eff3f6;color:#193651;max-width:1540px;margin:auto;padding:2rem}img{width:100%;margin-bottom:1rem}h2{margin-top:3rem}</style>
<h1>8.4 · Выдавливание объёма</h1><p>Первый повтор в UE 5.9.0. <a href="README.txt">Порядок проверки</a> · <a href="#wear">Одежда</a></p>
<h2>Нагрузка полосой без одежды</h2>'''
(d/'index.html').write_text(html+''.join(map(picture,sorted(d.glob('band*.png'))))+'<h1 id="wear">Одежда</h1>'+''.join(parts)+'</html>')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
files=sorted(p for p in d.iterdir() if p.name!='SHA256SUMS')
(d/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in files))
archive=out/(name+'.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in [*files,d/'SHA256SUMS']:z.write(p,name+'/'+p.name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in files:assert z.read(name+'/'+p.name)==p.read_bytes()
print(archive,sha(archive))
