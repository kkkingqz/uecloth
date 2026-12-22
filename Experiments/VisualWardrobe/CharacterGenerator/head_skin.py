"""Калибровка PR №8 на полосе перехода, полученной при стыковке с Anny."""
from pathlib import Path
import csv
import re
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


def generate(run, kit, out, key, seed, name, color, normal):
    for source, suffix in [(color, 'Color'), (normal, 'Normal')]:
        with Image.open(source) as im:
            if im.size != (4096, 4096):
                raise ValueError(f'Нужна карта 4096 × 4096: {source}')
            im.convert('RGB').save(out / f'{name}_{suffix}.png')
    table = out / f'Anny_{key}_{name}.csv'
    neck_table(out / f'Anny_{key}.bin', table)
    tools = Path(__file__).resolve().parents[1] / 'SkinTexture/MetaHumanHeads'
    log = out / 'skin.log'
    with tempfile.TemporaryDirectory(prefix='trp-skin-') as bake:
        run(log, sys.executable, tools / 'run_head.py', '--face-basecolor', color,
            '--face-normal', normal, '--neck-csv', table, '--out', out,
            '--res', '4096', '--bake-cache', bake, marker='done 4096 body_only',
            KIT=str(kit), TRP_SKIN_SEED=str(seed), TONE_RGB='')
    tone = re.search(r'head samples, tone (\d+),(\d+),(\d+)', log.read_text())
    if not tone or re.search(r'rows \d+ nan [1-9]', log.read_text()):
        raise ValueError(f'Проверить калибровку и нормали в {log}')
    for channel in ('BaseColor', 'Normal_DX', 'Roughness'):
        with Image.open(out / f'Anny_Body_{channel}.png') as im:
            if im.size != (4096, 4096) or im.mode != ('L' if channel == 'Roughness' else 'RGB'):
                raise ValueError(channel)
            im.verify()
    return list(map(int, tone.groups()))
