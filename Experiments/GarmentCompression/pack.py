"""Validate every frame and make one local portable copy for owner review."""
import sys
from pathlib import Path
from datetime import datetime,timezone
import hashlib
import zipfile
from PIL import Image
roots=list(map(Path,sys.argv[1:]))
out=roots[0].parent/(datetime.now(timezone.utc).strftime('%Y-%m-%d_%H-%M-%S-%fZ_')+'Anny_Teagan_compression_Linux')
out.mkdir()
print(out,flush=True)
files={}
for name in ['A30','A32','A34','D32','LOD','Refit30']:
    folder,=[r/name for r in roots if (r/name).is_dir()]
    panels=sorted(folder.glob('*.png'))
    assert len(panels)==(12 if name=='D32' else 17 if name=='A30' else 16)
    for f in panels+[folder/'compare.webp']+([folder/'release.webp'] if name=='A30' else []):
        with Image.open(f) as im:
            if f.suffix=='.webp':
                assert im.n_frames==(121 if f.name=='release.webp' else 181)
                for i in range(im.n_frames):
                    im.seek(i)
                    im.load()
            else:im.verify()
        files[name+'/'+f.name]=f
guidance=out/'README.txt'
guidance.write_text(f"""TRP · Этап 5 · Сдавливание · {out.name}

Распакуйте архив. На Linux x86-64 в каталоге этого файла выполните
sha256sum -c SHA256SUMS

Начните с A30/compare.webp в браузере. Вверху общий вид, ниже кисть и локоть. Внизу передняя часть поперечного сечения торса. Сетка сечения через 10 мм, линии рисунка на одежде через 5 см. Слева T0, в центре S2 T1, справа B3 T2. В S2 положение ткани совпадает с T0. В B3 ткань может смещаться за кожей. Серая линия показывает тело без давления, оранжевая показывает кожу, зелёная показывает ткань. Глубина дана по всей поверхности. Сравните видимый контур и рисунок на 5, 6 и 7,25 с. На PNG в тех же каталогах есть пройма, горловина, спинка и низ.

В A30/release.webp показано снятие нагрузки на 2 секунды и повторное надевание. На время снятия линия ткани исчезает. Кожа должна вернуться к серой линии и снова сжаться.
В LOD сравните центр и правую колонку на сгибе между 5 и 7,5 с и сразу после. Справа в этот период зафиксирован прижим.
В Refit30 слева исходная примерка с B3 T2. В центре и справа одни и те же лекала повторно посажены на сжатое тело. Сравните складки рукавов, проймы и боковые швы.
В A32 и A34 повторяется общий сценарий. В D32 проверьте кадр 126 при совмещении наклона и сгиба.

Это записи вершин первого повтора из UnrealEditor 5.9, CPU-отрисовка, без интерактивной камеры. Расчёт 60 Гц, показ каждого четвёртого кадра, при снятии каждого второго. Укажите в замечаниях файл, кадр и колонку. Важнее всего, видна ли польза от B3 с обычного расстояния и заметен ли переход в LOD.
""")
files[guidance.name]=guidance
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=out/'SHA256SUMS'
manifest.write_text(''.join(f'{digest(p)}  {n}\n' for n,p in files.items()))
archive=out/(out.name+'.zip')
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_STORED) as z:
    for n,p in files.items():z.write(p,out.name+'/'+n)
    z.write(manifest,out.name+'/'+manifest.name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for n,p in files.items():assert digest(p)==hashlib.sha256(z.read(out.name+'/'+n)).hexdigest()
(out/'archive.sha256').write_text(f'{digest(archive)}  {archive.name}\n')
print(archive,len(files),archive.stat().st_size)
