"""Local portable technical review of recorded results, no runtime dependencies."""
import hashlib
import sys
import zipfile
from pathlib import Path
from PIL import Image

folder=Path(sys.argv[1])
identifier=folder.name
files=sorted((folder/'media').glob('*'))+sorted((folder/'routes').glob('*'))
assert len([p for p in files if p.suffix=='.webp'])==10
assert len([p for p in files if p.suffix=='.png'])==88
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
readme.write_text(f'''TRP · Этап 3 · {identifier}

Проверка локальной записи для Linux x86-64. После распаковки в каталоге с этим файлом выполните
sha256sum -c SHA256SUMS

Откройте media/elbow_32.png и media/elbow_34.png. На каждом листе показан один сгиб с двух сторон. Полный вид — в comparison_32.png и comparison_34.png. В файлах WebP из media сравните режимы слева и справа. Открываются в браузере. Начните с playback_32_slide_glide.webp. Следите за скоплением ткани изнутри локтя, растяжением сетки снаружи и возвратом края. Сравните с размером 34. Линейка на ткани нанесена через 5 см по исходной выкройке.

stock — штатный Chaos, четыре подшага
skin — B0, перенос по скелету
raw — B1, прямой поворот со сглаживанием
slide — тот же поворот со сдвигом края
fixed и smooth — добавлена вторичная динамика с фиксированной картой и плавным переключением
pose — B1, постепенный сгиб при подготовке поз
glide — постепенный сгиб со сдвигом

Покой до 5 с. Медленный сгиб достигает максимума на 6 с, быстрый на 7,25 с. Наклон на 8 с, поворот на 9 с. При сдвиге край поднимается, в режиме glide ожидается более гладкий локоть. Сравните, не выглядит ли он чрезмерно натянутым. При наклоне проверьте низ и горловину. В routes кадры 40 и 140 соответствуют одной позе после разных движений. При замечаниях укажите имя файла и кадр.

Это траектории первого повтора из UnrealEditor 5.9 без графики. Изображения построены по координатам манекена и видимого полотна программным растеризатором. WebP показывает каждый четвёртый кадр из 60 Гц с паузой в конце. Быстрые дефекты могут быть пропущены. Для крупных планов используйте PNG. Исполняемых файлов и управления камерой здесь нет.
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
