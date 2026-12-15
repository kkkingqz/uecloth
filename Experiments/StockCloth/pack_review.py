"""Local portable technical review of recorded results, no runtime dependencies."""
import hashlib
import sys
import zipfile
from pathlib import Path
from PIL import Image

folder=Path(sys.argv[1])
identifier=folder.name
files=sorted((folder/'media').glob('*'))
assert len([p for p in files if p.suffix=='.webp'])==6
for path in files:
    with Image.open(path) as im:
        if path.suffix=='.webp':
            assert im.n_frames==181 and im.size==(1260,644)
            for i in range(im.n_frames):
                im.seek(i)
                im.load()
        else:
            im.verify()
readme=folder/'README.txt'
readme.write_text(f'''TRP · Этап 2 · {identifier}

Записи первого повтора. Откройте WebP в браузере на Linux x86-64. Оба размера сняты в одной позе и с одним освещением. Камера следует за перемещением. Вычисления выполнялись в UnrealEditor 5.9 на Linux без графики. Изображения построены по координатам ткани и тела локальным растеризатором. В архиве нет исполняемых файлов.

Проверка целостности из каталога распакованного архива
sha256sum -c SHA256SUMS

Начните с media/comparison_32.png и media/comparison_34.png. Внутри каждого столбца меняется только способ расчёта. В роликах имя задаёт профиль, затем слева и справа указаны режимы.
base — два подшага
substeps — четыре подшага
thick — два подшага и утолщённый контакт
skin — перенос по скелету без вторичной динамики

Сравните положение низа и горловины через 5 с, сгиб руки на 6 и 7,25 с и наклон на 8 с. При четырёх подшагах ожидается меньше провисания. На локтях остаются резкие складки. На простом переносе ткань следует за рукой без самостоятельного скольжения. Отметьте замеченные проколы, дрожание и ощущение растяжения. Для замечания укажите размер, режим и номер кадра. Номер соответствует исходной траектории 60 Гц. WebP показывает каждый четвёртый кадр с близкой к исходной длительностью и паузой в конце. PNG дают более подробные виды. Серый цвет обозначает поверхность манекена, бирюзовый — полотно с разметкой через 5 см в покое. Это запись, камеры и физика не интерактивны.
''')
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
files.append(readme)
manifest=folder/'SHA256SUMS'
manifest.write_text(''.join(f'{digest(p)}  {p.relative_to(folder)}\n' for p in files))
archive=folder/(identifier+'.zip')
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_STORED) as z:
    for p in files+[manifest]:
        z.write(p,Path(identifier)/p.relative_to(folder))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
(folder/'archive.sha256').write_text(f'{digest(archive)}  {archive.name}\n')
print(archive,len(files),archive.stat().st_size)
