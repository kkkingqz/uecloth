"""Локальная подготовка только проверенного пакета MHC_Natasha 5.6."""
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
        assert method == 3 and shift == 18 and n == (size + 2**shift - 1) >> shift
        j = start + 4*n
        parts = []
        for k, length in enumerate(struct.unpack_from(f'>{n}I', asset, start)):
            raw = min(size - (k << shift), 1 << shift)
            assert 0 < length <= raw
            chunk = asset[j:j+length]
            if raw != length:
                buf = ct.create_string_buffer(raw)
                if unpack(chunk, length, buf, raw) != raw:
                    raise ValueError(f'Не удалось распаковать блок {k}')
                chunk = buf.raw
            parts.append(chunk)
            j += length
        assert j == offset + total
        data = b''.join(parts)
    assert len(data) == size
    with Image.open(io.BytesIO(data)) as im:
        assert im.size == (4096, 4096) and im.format == 'PNG'
        im.verify()
    return data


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
    sdk = Path(os.environ['UE_ROOT']) / 'Engine/Source/Runtime/OodleDataCompression/Sdks/2.9.15'
    with tempfile.TemporaryDirectory(dir=out) as temp, original.open('rb') as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as asset:
        lib = Path(temp) / 'unpack.so'
        subprocess.run(['g++', '-fPIC', '-shared', '-I', sdk / 'include', Path(__file__).with_name('unpack.cpp'),
                        sdk / 'lib/Linux/liboo2corelinux64.a', '-o', lib], check=True)
        unpack = ct.CDLL(str(lib.resolve())).unpack
        unpack.argtypes = [ct.c_void_p, ct.c_longlong, ct.c_void_p, ct.c_longlong]
        unpack.restype = ct.c_longlong
        blocks = [m.start() for m in re.finditer(b'\xb7\x75\x63\x62', asset)]
        assert len(blocks) == 23
        for index, channel in [(0, 'BaseColor'), (4, 'Normal')]:
            offset = blocks[3+index]
            key = 44860 + 48*index
            assert asset[key:key+20] == asset[offset+32:offset+52]
            filename = out / f'Natasha_Face_{channel}.png'
            save(filename, read_png(asset, offset, unpack))
            print(filename.name, sha(filename))
    save(out / 'B.json', Path('Artifacts/makehuman104/body/B/profile.json').read_bytes())


if __name__ == '__main__':
    prepare(*map(Path, sys.argv[1:]))
