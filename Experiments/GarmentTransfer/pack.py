"""Local portable technical review of recorded results, no runtime dependencies."""
import hashlib
import sys
import zipfile
from pathlib import Path
from PIL import Image

folder=Path(sys.argv[1])
identifier=folder.name
files=sorted((folder/'common').glob('*'))+sorted((folder/'paths').glob('*'))
assert len([p for p in files if p.suffix=='.webp'])==4
assert len([p for p in files if p.suffix=='.png'])==56
for path in files:
    with Image.open(path) as im:
        if path.suffix=='.webp':
            assert im.n_frames==181 and im.size==(1500,758)
            for i in range(im.n_frames):
                im.seek(i)
                im.load()
        else:
            im.verify()
readme=folder/'README.txt'
readme.write_text(f'''TRP · Перенос одежды · Этап 4 · {identifier}

После распаковки на Linux x86-64 выполните в папке этого файла
sha256sum -c SHA256SUMS

Откройте common/Teagan_32_common.webp и common/Teagan_34_common.webp в браузере. Слева A, в центре D, справа F. Для одного ролика выкройка одна. Ожидается одинаковая величина подтягивания края, при этом складки, натяжение рисунка и положение низа зависят от фигуры. Линии нанесены на лекала через 5 см. Сравните на 5, 6, 7,25 и 8 с посадку на бедрах, возврат края и внешний локоть. В paths наклон и сгиб совмещены, кадры 40 и 140 показывают одну позу после разных движений. Внизу в каждой колонке крупно показаны кисть, локоть, низ и спинка. Для деталей проймы и горловины есть отдельные PNG.

Это запись первого повтора из UnrealEditor 5.9 без графики, растеризация по вершинам ткани и тела. Каждый четвёртый кадр из 60 Гц, с паузой в конце ролика. Приложения и интерактивной камеры нет. Для замечаний укажите фигуру, размер, файл и номер кадра.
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
