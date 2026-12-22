"""Повторное чтение готовой поверхности MRA2/MRA3 и проверка файлов по манифесту."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def surface(out, key):
    body = np.load(out / 'body' / key / 'dense.npz')['vertices_cm']
    with (out / 'head.bin').open('rb') as stream:
        source_count = int.from_bytes(stream.read(4), 'little')
        source = np.fromfile(stream, '<f4', 5 * source_count).reshape(-1, 5)[:, :3]
    with (out / f'Anny_{key}.bin').open('rb') as stream:
        def read(count, dtype='<i4', limit=None):
            a = np.fromfile(stream, dtype, count)
            if len(a) != count or not np.isfinite(a).all():
                raise ValueError('Повреждённый блок MRA2/MRA3')
            if limit is not None and (a.min() < 0 or a.max() >= limit):
                raise ValueError('Индекс MRA2/MRA3 вне диапазона')
            return a

        code, points, n, ring, size, render, corners = map(int, read(7))
        if (code not in (0x3241524D, 0x3341524D) or (points, ring) != (68558, 180)
                or not 0 < n < size - ring):
            raise ValueError('Неверный заголовок MRA2/MRA3')
        weld = read(render, limit=size)
        faces = weld[read(corners, limit=render)].reshape(-1, 3)
        read(4 * render, '<f4')
        anchors = read(3, limit=points)
        np.testing.assert_array_equal(read(9, '<f4').reshape(3, 3), body[anchors].astype('f'))
        scale, *shift = read(4, '<f4')
        read(2 * n, limit=points)
        read(n, '<f4')
        read(n, limit=ring)
        read(n, '<f4')
        xyz = read(3 * size, '<f4').reshape(-1, 3)
        pairs = read(2 * (size - n), limit=source_count).reshape(-1, 2)
        frac = read(size - n, '<f4')[:, None]
        read(2 * render, '<f4')
        if code == 0x3341524D:
            count = int(read(1)[0])
            if not 0 < count <= n or not np.all(np.diff(read(count, limit=n)) > 0):
                raise ValueError('Неверные индексы изменений B/S/T')
            read(count*2, limit=points)
            read(count*3, '<f4')
        if stream.read(1):
            raise ValueError('Лишние данные в MRA2/MRA3')
    # Лицо, глаза и зубы восстанавливаются из исходного LOD0, включая точки среза.
    a, b = source[pairs].astype(float).transpose(1, 0, 2)
    restored = (a + frac * (b - a)) * [scale, -scale, scale] + shift
    np.testing.assert_allclose(restored, xyz[n:] * 100, atol=5.e-5, rtol=0)
    # Одинаковые индексы в треугольниках полосы перехода и лица.
    for part in (faces[faces.min(1) < n], faces[faces.min(1) >= n]):
        ids = np.unique(part)
        np.testing.assert_array_equal(ids[(ids >= n) & (ids < n + ring)], np.arange(n, n + ring))
    return ring


def editor_assets(manifest):
    """Для пакетного запуска проверяем также постоянные файлы локального проекта UE."""
    info = manifest['editor']
    if not info.get('verified'):
        raise ValueError('Нет отметки о повторном открытии Blueprint')
    character = manifest['head']['name']
    package = manifest['package']
    source = package['root'] + '/' + character
    assets = {key: info[key] for key in ('blueprint', 'mesh', 'material', 'head')}
    assets['character'] = source
    assets['dna'] = package['root'] + '/FullRig/DNA/' + character + '_Head'
    folder = info['material'].rsplit('/', 1)[0]
    face = character.removeprefix('MHC_')
    for texture in ('Anny_Body_BaseColor', 'Anny_Body_Normal_DX', 'Anny_Body_Roughness',
                    face + '_Color', face + '_Normal'):
        assets[texture] = folder + '/' + texture
    for slot, groom in package['grooms'].items():
        assets['binding_' + slot] = groom['binding'].split('.')[0]
    content = Path(__file__).resolve().parents[3] / 'Content'
    hashes = manifest['head']['sha256']
    for key, asset in assets.items():
        if not asset.startswith('/Game/TRPGenerated/MetaHuman/') or '..' in asset:
            raise ValueError(f'Недопустимый путь UE {asset}')
        file = content / (asset.removeprefix('/Game/') + '.uasset')
        if not file.is_file() or not file.stat().st_size:
            raise ValueError(f'Не найден ресурс {asset}')
        expected = hashes.get('rig' if key == 'head' else key)
        if expected and digest(file) != expected:
            raise ValueError(f'Изменён исходный ресурс {asset}')
    print('Blueprint', assets['blueprint'])


if __name__ == '__main__':
    root = Path(sys.argv[1])
    manifest = json.loads((root / 'manifest.json').read_text())
    for file, expected in manifest['sha256'].items():
        if digest(root / file) != expected:
            raise ValueError(f'Изменён файл {file}')
    print('Общих точек шеи', surface(root, manifest['profile']['id']))
    if 'package' in manifest:
        editor_assets(manifest)
