"""Обратное чтение матриц из UE для потока B/S/T и двухслойных комплектов B/L."""
import csv
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from MotionHistory.prepare import unpack
from TissueLab.layout import layout


def check_matrices(path, offset, width, expected):
    # Через каждые 1–2 МБ записана следующая поза. Читаем только матрицы.
    assert path.stat().st_size == offset + len(expected)*width*4
    with path.open('rb', buffering=0) as f:
        for i, frame in enumerate(expected):
            f.seek(offset + i*width*4)
            if f.read(frame.nbytes) != frame.astype('<f4', copy=False).tobytes():
                raise ValueError(f'{path}, кадр {i}, матрицы UE не совпали с дорожкой')


def check_stream(root, names):
    source = root/'gait/parts'
    dest = root/'gait/parts-run'
    route = [line.split() for line in (source/'route.txt').read_text().splitlines()]
    for body in 'BST':
        _, ids, clips = unpack(source, body)
        expected = np.concatenate([clips[key] for _, key in route])
        n, joints = expected.shape[:2]
        assert joints == len(names)
        np.testing.assert_array_equal(np.load(source/(body+'.rig.npz'))['labels'], names)
        # Матрицы, базовая поверхность и три слоя смещений активных точек.
        width = joints*12 + 3*len(np.load(root/'rigs'/body/'rig.npz')['vertices_cm']) + 9*len(ids)
        path = dest/(body+'_stream.bin')
        header = np.fromfile(path, '<i4', 1+len(ids))
        np.testing.assert_array_equal(header, np.r_[n, ids])
        check_matrices(path, header.nbytes, width, expected)
        print(body, n, 'кадров совпали с входными матрицами')


def check_dressed(root, run, names):
    header = np.fromfile(run/'main/motion/B.bin', '<i4', 5)
    version, vertices, active = map(int, header[:3])
    assert version == layout(names)[0]
    entries = []
    for line in (run/'main/plan.txt').read_text().splitlines():
        name, outfit, clip, _, _, _, count, *_ = line.split()
        folder = run/name
        count = int(count)
        width = len(names)*12 + 3*vertices + 6*active
        path = folder/'source.bin'
        expected = np.load(root/'dressed'/(clip+'.npy'))
        assert expected.shape == (count, len(names), 3, 4)
        check_matrices(path, 0, width, expected)
        shown = np.load(folder/'shown.npy', mmap_mode='r')
        mixed = np.load(folder/'mixed.npy', mmap_mode='r')
        final = np.fromfile(run/'main'/(name+'.bin'), '<f4').reshape(shown.shape)
        assert len(shown) == count and np.isfinite(final).all()
        np.testing.assert_array_equal(shown, final)
        correction = np.linalg.norm(shown - mixed, axis=2).max(axis=1)*1000
        assert np.isfinite(correction).all()
        entries.append(dict(outfit=outfit, clip=clip, frames=count, joints=len(names),
                            vertices=shown.shape[1], peak_step=int(correction.argmax()),
                            display_fix_mm=float(correction.max())))
    assert entries
    with (root/'dressed.csv').open('w') as f:
        writer = csv.DictWriter(f, entries[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(entries)
    print(sum(row['frames'] for row in entries), 'кадров с одеждой, проверены матрицы и результат UE')


if __name__ == '__main__':
    root = Path(sys.argv[1])
    names = (root/'Editor/bones.txt').read_text().splitlines()
    check_stream(root, names)
    check_dressed(root, root/'cross2', names)
