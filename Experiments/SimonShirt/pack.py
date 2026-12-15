"""Local playback for Linux x86-64. Verify every frame and round-trip archive bytes."""
from pathlib import Path
import hashlib,sys,zipfile
from PIL import Image
from study import c

src,hem=map(Path,sys.argv[1:])
out=c.fresh('Anny_A_Simon_34_Linux')
print(out,flush=True)
files={}
for name in ['common','paths']:
    folder=src/name
    assert len(list(folder.glob('*.png')))==16
    for f in [*sorted(folder.glob('*.png')),folder/'motion.webp',hem/(name+'_hem.png')]:
        with Image.open(f) as im:
            if f.suffix=='.webp':
                assert im.size==(1480,932)
                assert im.n_frames==181
                for i in range(im.n_frames):
                    im.seek(i)
                    im.load()
            else:im.verify()
        files[name+'/'+f.name]=f
guide=out/'README.txt'
guide.write_text(f"""TRP · Этап 7 · {out.name}
Anny A · FreeSewing Simon 34 · UE 5.9.0 · Linux x86-64

Распакуйте ZIP. В каталоге с этим файлом выполните
sha256sum -c SHA256SUMS

Откройте common/motion.webp в браузере. Слева застёгнуты восемь точек рубашки, в центре пять, справа полочки раздельны. Золотые точки показывают жёсткие соединения. Жёлтая полоса и сетка через 5 см служат ориентирами. Число под каждой колонкой показывает расстояние между верхними точками полочек.

Сравните воротник и просветы между пуговицами в compare_300.png. На кадрах 360 и 435 рука согнута на один угол с разной скоростью. Посмотрите на манжету и пройму. В common_hem.png виден нижний край сзади при наклоне. Верхний ряд показывает исходный вид, нижний отмечает проблемные треугольники.

В paths/motion.webp сгиб и наклон меняют порядок. Сравните 40 и 140. В paths_hem.png на кадре 127 обратите внимание на зубцы внизу спинки справа. Для каждого состояния рядом есть крупные виды шести участков. Для замечаний достаточно имени файла, колонки и номера кадра.

Это локальная запись вершин из редактора UE с технической отрисовкой на CPU. Показан каждый четвёртый кадр из 60 Гц. Три отдельные примерки, застёжка во время движения не переключается. Фурнитура, толщина планок и нахлёст упрощены. Интерактивного управления нет.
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
