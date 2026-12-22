"""Калибровка PR №8 на полосе перехода, полученной при стыковке с Anny."""
from pathlib import Path
import csv
import hashlib
import json
import os
import shutil
import sys
import tempfile

import numpy as np
from PIL import Image


def neck_table(path, dest):
    with path.open('rb') as f:
        code, _, body, _, _, count, corners = np.fromfile(f, '<i4', 7).tolist()
        if code != 0x3241524D:
            raise ValueError('Нужна нейтральная поверхность MRA2')
        weld = np.fromfile(f, '<i4', count)
        triangles = np.fromfile(f, '<i4', corners).reshape(-1, 3)
        uv, flags = (np.fromfile(f, '<f4', 2 * count).reshape(-1, 2) for _ in range(2))
        f.seek(-8 * count, 2)
        head = np.fromfile(f, '<f4', 2 * count).reshape(-1, 2)
    strip = triangles[flags[triangles, 1].all(axis=1)]
    # Для калибровки нужны две границы сетки. Вес материала на обеих может быть 1.
    upper = weld[strip] >= body
    if not len(strip) or not upper.any(1).all() or upper.all(1).any():
        raise ValueError('Некорректная полоса перехода')
    with dest.open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow('triangle corner point anny_u anny_v_down head_u head_v_down head_weight'.split())
        for i, tri in enumerate(strip):
            for j, k in enumerate(tri):
                writer.writerow([i, j, weld[k], *uv[k], *head[k], int(weld[k] >= body)])


# Размер запекания Anny_S и карт одной сборки, ГБ, с запасом.
BAKE_GB = {4096: .8, 8192: 3.}
MAPS_GB = {4096: .5, 8192: 1.5}


def bake_cache(kit, tools):
    """Постоянный кеш запекания: ключ — SHA сетки Anny_S и скрипта bake.py."""
    digest = hashlib.sha256()
    bake = tools / 'bake.py' if (tools / 'bake.py').is_file() else tools.parent / 'tools/bake.py'
    for path in (Path(kit) / 'Meshes/Anny_S.glb', bake):
        digest.update(path.read_bytes())
    root = Path(os.getenv('TRP_SKIN_BAKE_CACHE', 'Artifacts/skin-bake-cache')) / digest.hexdigest()[:16]
    root.mkdir(parents=True, exist_ok=True)
    return root


def need_free(path, gigabytes):
    free = shutil.disk_usage(path).free / 2**30
    if free < gigabytes:
        raise ValueError(f'Для сборки кожи нужно {gigabytes:.1f} ГБ свободного места в {path}, есть {free:.1f} ГБ')


def calibration(out, resolution):
    """Тон шеи из итогового файла gen.py. Файл с результатом надёжнее текста журнала."""
    path = out / 'Anny_Body_report.json'
    if not path.is_file():
        raise ValueError(f'Сборка кожи не записала {path.name}')
    report = json.loads(path.read_text())
    tone = report.get('tone')
    if not (isinstance(tone, list) and len(tone) == 3 and all(type(c) is int and 0 <= c <= 255 for c in tone)):
        raise ValueError(f'В {path.name} нет тона шеи головы')
    if report.get('resolution') != resolution or not report.get('body_only'):
        raise ValueError(f'{path.name} описывает другую сборку: {report}')
    if report.get('bad_normals'):
        raise ValueError(f"В картах нормалей заменено {report['bad_normals']} пикселей, проверить {path.name}")
    return tone


def generate(run, kit, out, key, seed, name, color, normal, resolution=8192):
    """Карты тела 4096 для UE. При resolution=8192 кожа собирается в 8192 и уменьшается до 4096."""
    if resolution not in (4096, 8192):
        raise ValueError(f'Разрешение сборки кожи 4096 или 8192, получено {resolution}')
    for source, suffix in [(color, 'Color'), (normal, 'Normal')]:
        with Image.open(source) as im:
            if im.size != (4096, 4096):
                raise ValueError(f'Нужна карта 4096 × 4096: {source}')
            im.convert('RGB').save(out / f'{name}_{suffix}.png')
    table = out / f'Anny_{key}_{name}.csv'
    neck_table(out / f'Anny_{key}.bin', table)
    tools = Path(__file__).resolve().parents[1] / 'SkinTexture/MetaHumanHeads'
    log = out / 'skin.log'
    cache = bake_cache(kit, tools)
    sizes = sorted({resolution, 4096})
    missing = [r for r in sizes if not (cache / str(r) / 'pos.npy').is_file()]
    need_free(cache, sum(BAKE_GB[r] for r in missing))
    need_free(out, MAPS_GB[resolution])
    # Запекание идёт во временный каталог рядом с кешем и переносится в кеш только после успеха,
    # поэтому прерванный запуск не оставляет в кеше неполных файлов.
    with tempfile.TemporaryDirectory(dir=cache, prefix='stage-') as stage:
        for r in sizes:
            if r not in missing:
                (Path(stage) / str(r)).symlink_to(cache / str(r), target_is_directory=True)
        run(log, sys.executable, tools / 'run_head.py', '--face-basecolor', color,
            '--face-normal', normal, '--neck-csv', table, '--out', out,
            '--res', str(resolution), '--bake-cache', stage, marker=f'done {resolution} body_only',
            KIT=str(kit), TRP_SKIN_SEED=str(seed), TONE_RGB='')
        for r in missing:
            try:
                (Path(stage) / str(r)).rename(cache / str(r))
            except OSError:
                pass  # Параллельный запуск уже положил это запекание в кеш.
    tone = calibration(out, resolution)
    if resolution != 4096:
        # Исходные карты 8192 в UE не идут, рядом с манифестом остаются только 4096.
        shutil.rmtree(out / str(resolution))
    for channel in ('BaseColor', 'Normal_DX', 'Roughness'):
        with Image.open(out / f'Anny_Body_{channel}.png') as im:
            if im.size != (4096, 4096) or im.mode != ('L' if channel == 'Roughness' else 'RGB'):
                raise ValueError(channel)
            im.verify()
    return tone
