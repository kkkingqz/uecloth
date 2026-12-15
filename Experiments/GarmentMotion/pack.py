"""Local playback for Linux x86-64. Verify every frame and round-trip archive bytes."""
from pathlib import Path
import hashlib,sys,zipfile
from PIL import Image
from prepare import fresh

src=Path(sys.argv[1])
out=fresh('Anny_A_Teagan_arm_motion_Linux')
files={}
for name in ['common','paths']:
    folder=src/name
    assert len(list(folder.glob('*.png')))==16
    for f in [*sorted(folder.glob('*.png')),folder/'motion.webp',folder/'slow.webp']:
        with Image.open(f) as im:
            if f.suffix=='.webp':
                assert im.size==(1640,892)
                assert im.n_frames==(181 if f.stem=='motion' else 31 if name=='common' else 81)
                for i in range(im.n_frames):
                    im.seek(i)
                    im.load()
            else:im.verify()
        files[name+'/'+f.name]=f
guide=out/'README.txt'
guide.write_text(f"""TRP · Этап 6 · {out.name}

Распакуйте архив. В Linux x86-64 в каталоге этого файла выполните
sha256sum -c SHA256SUMS

Откройте common/motion.webp в браузере. Вверху угол сгиба без одежды, ниже слева направо обычный рукав 34, тесный 30, рукав 34 с длинной и с короткой контрольными лентами. Все углы отсчитаны от исходной позы. Кольцо отмечает запястье без ограничений, точка показывает реальное положение запястья в записи. Жёлтая поперечная полоса нанесена на ткань. Изогнутый внешний канал с двумя метками изображает путь контрольной ленты. Пунктир показывает крепления условно. Свободная длина хранится на конце.

На 6 и 7,25 с рукав 30 натягивается сильнее 34. У обеих вещей запястье должно совпадать с кольцом. Последняя колонка показывает ограничение до 50,4° из запрошенных 68°. Отрицательный запас означает дефицит для запрошенной позы при полностью использованных упорах. При обратном движении рука освобождается. В common/slow.webp замедленно показаны все 31 положение быстрого сгиба и возврата.
В paths/motion.webp наклон и сгиб следуют в разном порядке. Сравните кадры 40 и 140 на PNG. Для сравнения положения манжеты и складок есть крупные планы. В листах с деталями показаны только тело и трикотаж. Канал показан на сравнительных листах и в роликах.
Важны заметность ограничения, резкость остановки и поведение рукава при возврате. Укажите имя файла, колонку и кадр.

Запись вершин UE 5.9, CPU-визуализация. В общем видео показан каждый четвёртый кадр из 60 Гц, в замедленных роликах каждый кадр. Камера в крупном виде движется с плечом. Это запись без интерактивного управления.
""")
files[guide.name]=guide
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=out/'SHA256SUMS'
manifest.write_text(''.join(f'{sha(f)}  {name}\n' for name,f in files.items()))
files[manifest.name]=manifest
target=out/(out.name+'.zip')
with zipfile.ZipFile(target,'x') as archive:
    for name,path in files.items():archive.write(path,out.name+'/'+name)
with zipfile.ZipFile(target) as archive:
    assert archive.testzip() is None
    for name,path in files.items():assert hashlib.sha256(archive.read(out.name+'/'+name)).hexdigest()==sha(path)
(out/'archive.sha256').write_text(f'{sha(target)}  {target.name}\n')
print(target.stat().st_size,sha(target))
