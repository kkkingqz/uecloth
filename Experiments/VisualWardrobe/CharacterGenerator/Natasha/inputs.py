"""Чтение таблицы FEditorBulkData редактируемого MetaHuman и входов старого опыта."""
import ctypes as ct
import hashlib
import io
import mmap
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from PIL import Image


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def save(path, data):
    if path.exists():
        if sha(path) != hashlib.sha256(data).hexdigest():
            raise ValueError(f'Файл уже существует с другим содержимым {path}')
    else:
        with path.open('xb') as f:
            f.write(data)


def read_png(asset, offset, unpack):
    method, _, _, shift, n, size, total = struct.unpack_from('>BBBBIQQ', asset, offset+8)
    start = offset + 64
    if method == 0:
        data = asset[start:offset+total]
    else:
        if method != 3 or shift != 18 or n != (size + 2**shift - 1) >> shift:
            raise ValueError('Неизвестный формат блока карт лица')
        j = start + 4*n
        parts = []
        for k, length in enumerate(struct.unpack_from(f'>{n}I', asset, start)):
            raw = min(size - (k << shift), 1 << shift)
            if not 0 < length <= raw or j+length > offset+total:
                raise ValueError('Неверная длина сжатого блока')
            chunk = asset[j:j+length]
            if raw != length:
                buf = ct.create_string_buffer(raw)
                if unpack(chunk, length, buf, raw) != raw:
                    raise ValueError(f'Не удалось распаковать блок {k}')
                chunk = buf.raw
            parts.append(chunk)
            j += length
        if j != offset + total:
            raise ValueError('Размер блока не совпал с заголовком')
        data = b''.join(parts)
    if len(data) != size:
        raise ValueError('Карта лица неполна')
    with Image.open(io.BytesIO(data)) as im:
        if im.width != im.height or im.width > 8192 or im.format != 'PNG':
            raise ValueError('Требуется квадратная карта лица PNG до 8192')
        im.verify()
    return data



def face_blocks(asset):
    # UMetaHumanCharacter::Serialize пишет состояния и DNA лица и тела,
    # затем EFaceTextureType по порядку. Пустые записи не имеют блока.
    offsets = {}
    for m in re.finditer(b'\xb7\x75\x63\x62', asset):
        start = m.start()
        if start+64 > len(asset):
            continue
        size, total = struct.unpack_from('>QQ', asset, start+16)
        if not 0 < size <= 512*1024**2 or total < 64 or start+total > len(asset):
            continue
        token = asset[start+32:start+52] + struct.pack('<Q', size)
        offsets.setdefault(token, start)
    # У каждой записи 20 байт идентификатора данных и 8 байт размера.
    # Проверяем ссылки сразу на всю последовательность девяти карт лица.
    candidates = []
    for token, offset in offsets.items():
        row = asset.find(token, 0, offset)
        if row < 0:
            continue
        first = row + 4*48
        if all(asset[first+i*48:first+i*48+28] in offsets for i in range(9)):
            candidates.append((row, first))
    if not candidates:
        raise ValueError('Не найдена таблица исходных текстур лица в MetaHuman Character')
    _, first = min(candidates)
    return [offsets[asset[first+i*48:first+i*48+28]] for i in (0,4)]


def extract_face(original, out):
    sdk = Path(os.environ['UE_ROOT']) / 'Engine/Source/Runtime/OodleDataCompression/Sdks/2.9.15'
    with tempfile.TemporaryDirectory(dir=out) as temp, original.open('rb') as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as asset:
        lib = Path(temp) / 'unpack.so'
        subprocess.run(['g++', '-fPIC', '-shared', '-I', sdk / 'include', Path(__file__).with_name('unpack.cpp'),
                        sdk / 'lib/Linux/liboo2corelinux64.a', '-o', lib], check=True)
        unpack = ct.CDLL(str(lib.resolve())).unpack
        unpack.argtypes = [ct.c_void_p, ct.c_longlong, ct.c_void_p, ct.c_longlong]
        unpack.restype = ct.c_longlong
        for offset, channel in zip(face_blocks(asset), ('BaseColor','Normal')):
            filename = out / f'{channel}.png'
            save(filename, read_png(asset, offset, unpack))
            print(filename.name, sha(filename))


def prepare(package, out):
    if sha(package) != 'b81039763fc3412e0248ef87ae134a1995642e3e54b02a594991ea34b005ca33':
        raise ValueError('Другой пакет. Требуется проверить формат блоков и зависимости')
    original = Path('Content/TRPGenerated/MetaHuman/Natasha/MHC_Natasha.uasset')
    original.parent.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    if not original.exists():
        with ZipFile(package) as z, z.open(original.name) as src, original.open('xb') as dst:
            shutil.copyfileobj(src, dst)
    if sha(original) != 'd5ab109659a346faee0f6a94049e3ba86733ed72854a968057e9d37f06841f76':
        raise ValueError('Исходный персонаж изменён')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        extract_face(original, Path(tmp))
        for channel in ('BaseColor', 'Normal'):
            save(out / f'Natasha_Face_{channel}.png', (Path(tmp) / f'{channel}.png').read_bytes())
    save(out / 'B.json', Path('Artifacts/makehuman104/body/B/profile.json').read_bytes())


if __name__ == '__main__':
    prepare(*map(Path, sys.argv[1:]))
