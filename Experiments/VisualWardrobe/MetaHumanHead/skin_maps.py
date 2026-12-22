"""Карты из локального сохранённого персонажа Миры, без обращения к сервисам."""
from pathlib import Path
import re
import io
import sys

import numpy as np
from PIL import Image


def extract(out, asset=Path('Content/TRPGenerated/MetaHuman/MHC_Mira25.uasset'), cut_cm=146.5):
    data = asset.read_bytes()
    # В локальном сохранении UE две карты лица 4K лежат как цельные PNG.
    # Упакованные блоки и другие варианты сериализации здесь не читаем.
    signature = b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR' + (4096).to_bytes(4, 'big') * 2
    found = [m.start() for m in re.finditer(re.escape(signature), data)]
    if len(found) != 2:
        raise ValueError(f'В {asset} ожидаются две карты лица 4096 в PNG, найдено {len(found)}. '
                         'Пересохраните персонажа в UE без сжатия карт')
    color, normal = found
    for pos, name in ((color, 'Color'), (normal, 'Normal')):
        stream = io.BytesIO(data[pos:])
        with Image.open(stream) as image:
            image.verify()
        with Image.open(stream) as image:
            if image.size != (4096, 4096):
                raise ValueError('Неверное разрешение карты')
            rgb = np.array(image.resize((8, 8)))[:, :, :3].mean((0, 1))
            if (rgb[2] > 235) != (name == 'Normal'):
                raise ValueError('Неожиданный порядок карт лица')
            image.convert('RGB').save(out / f'Mira_{name}.png')
    with (out / 'head.bin').open('rb') as f:
        n = np.fromfile(f, '<i4', 1)[0]
        head = np.fromfile(f, '<f4', n * 5).reshape(n, 5)
    uv = head[np.abs(head[:, 2] - cut_cm) < .6, 3:]
    if not len(uv) or not np.all((0 <= uv) & (uv < 1)):
        raise ValueError('Неверная развёртка шеи')
    x, y = (4096 * uv).astype(int).T
    rgb = np.asarray(Image.open(out / 'Mira_Color.png'))[y, x]
    return np.round(np.median(rgb, axis=0)).astype(int).tolist()


if __name__ == '__main__':
    print(','.join(map(str, extract(Path(sys.argv[1])))))
