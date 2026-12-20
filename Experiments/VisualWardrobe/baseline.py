"""Catalogue frozen local inputs. No writing to UE1 or overwriting a baseline."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'Docs/Reports/VisualWardrobe/V00'
MATRIX = Path('2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments')
UPDATE = Path('2026-12-19_22-14-10Z_UE1_4_Interactive_Room_Vulkan/update')
ARCHIVE = 'TRP_UE1.4.1_Linux_x86_64_20261219_2259Z_b80431d.tar.zst'
RELEASE = '8239dc1413d7b399e54745697b2f240b115647eb0261e123f34258ec4b57f878'
P0 = Path('2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz')
CORE = Path('2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T')
PROFILES = Path('2026-12-18_21-20-25Z_SF7_Anny_B_T_Regional_Tissue')
BODIES = ('B', 'S', 'T')
GARMENTS = ('W09', 'W21', 'W30', 'W44', 'W49')


def files():
    yield UPDATE / ARCHIVE
    yield UPDATE / 'Linux/SHA256SUMS'
    yield MATRIX / 'Room/bodies.txt'
    for body in BODIES:
        base = MATRIX / body
        yield P0 / body / 'profile.json'
        yield P0 / body / 'neutral.npz'
        yield P0 / body / 'topology.npz'
        yield base / 'rig.npz'
        yield base / 'surface.npz'
        yield base / 'preset.json'
        if body == 'S':
            yield CORE / 'S/Reserve.npz'
            for block in range(3):
                yield base / f'block{block}/free/trajectory.npz'
        else:
            yield base / 'Reserve.npz'
            yield PROFILES / body / 'free/trajectory.npz'
            yield PROFILES / body / 'targets.npz'
        yield MATRIX / 'Room' / body / 'wardrobe.txt'
        if body != 'S':
            yield MATRIX / 'Room' / body / 'zones.csv'
        for item in GARMENTS:
            yield base / f'{item}.npz'
            room = MATRIX / 'Room' / body / item
            for filename in ('sf7.bin', 'frames.json', 'clips.txt', 'color.txt'):
                yield room / filename
            if (body, item) == ('B', 'W49'):
                yield room / 'fit.txt'
            elif item != 'W09' or body == 'B':
                yield room / 'support.bin'
                yield room / 'fabric.txt'
        for block in range(3):
            b = base / f'block{block}'
            yield b / 'clips.json'
            yield b / 'targets.npz'
            for item in GARMENTS:
                for f in ('trajectory.npz', 'measured.csv', 'body.npy', 'cloth.npy'):
                    yield b / item / f


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def snapshot(root, destination):
    paths = sorted(files())
    missing = [str(p) for p in paths if not (root / p).is_file()]
    if missing:
        raise ValueError(missing)
    with destination.open('x') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(('path', 'bytes', 'sha256'))
        for p in paths:
            writer.writerow((p, (root / p).stat().st_size, digest(root / p)))
            stream.flush()


def check(ok, subject):
    if not ok:
        raise ValueError(str(subject))


def table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def verify_files(root, full):
    rows = table(REPORT / 'files.csv')
    expected = {Path(r['path']): r for r in rows}
    check(len(rows) == len(expected) and set(expected) == set(files()), 'file list')
    check(expected[UPDATE / ARCHIVE]['sha256'] == RELEASE, 'release digest')
    for path, row in expected.items():
        check((root / path).stat().st_size == int(row['bytes']), path)
        if full or int(row['bytes']) < 16 * 1024**2:
            check(digest(root / path) == row['sha256'], path)
    packaged = {}
    for line in (root / UPDATE / 'Linux/SHA256SUMS').read_text().splitlines():
        sha, p = line.split(maxsplit=1)
        if p.startswith('./Room/'):
            packaged[MATRIX / Path(p)] = sha
    room = {p: r['sha256'] for p, r in expected.items() if p.is_relative_to(MATRIX / 'Room')}
    check(packaged == room, ('Room vs UE1.4.1', set(packaged) ^ set(room),
                              [str(p) for p in room if room[p] != packaged.get(p)]))
    return dict(files=len(rows), bytes=sum(int(r['bytes']) for r in rows), room_files=len(room))


def keyed(path, *keys):
    rows = table(path)
    lookup = {tuple(r[k] for k in keys): r for r in rows}
    check(len(rows) == len(lookup), f'duplicate in {path}')
    return lookup


def verify_matrix(matrix, compare):
    import numpy as np
    archive = ROOT / 'Docs/Reports/BakedWardrobe'
    catalog = keyed(archive / 'UE1_3/catalog.csv', 'body', 'garment', 'clip')
    results = keyed(archive / 'UE1_3/results.csv', 'body', 'item', 'clip')
    gpu = keyed(archive / 'UE1_4/clips.csv', 'body', 'item', 'clip', 'mode')
    pairs = keyed(ROOT / 'Tasks/UE1.csv', 'body', 'item')
    counts = dict(pairs=0, hybrid_pairs=0, blocks=0, clips=0, frames=0, hybrid_clips=0,
                  hybrid_frames=0, runs=0, gpu_ticks=0)
    for b in BODIES:
        base = matrix / b
        with np.load(base / 'surface.npz') as surface:
            check(surface['vertices_cm'].shape == (68558, 3), b)
            check(surface['faces'].shape == (137100, 3), b)
        for w in GARMENTS:
            room = matrix / 'Room' / b / w
            hybrid = not (w == 'W09' and b in 'ST' or (b, w) == ('B', 'W49'))
            check((room / 'support.bin').is_file() == hybrid, room)
            counts['pairs'] += 1
            counts['hybrid_pairs'] += int(hybrid)
            pair = pairs.pop((b, w))
            check(pair['size'] == 'L' and pair['available_clips'] == '13', pair)
            with np.load(base / f'{w}.npz') as garment, np.load(matrix / 'S' / f'{w}.npz') as control:
                check(set(garment.files) == set(control.files), w)
                for field in set(control.files) - {'start'}:
                    check(np.array_equal(garment[field], control[field]), (b, w, field))
                n = len(garment['start'])
            stream = room / 'sf7.bin'
            index = json.loads((room / 'frames.json').read_text())
            labels = [line.split('|') for line in (room / 'clips.txt').read_text().splitlines()]
            check(labels.pop(0) == [f'Anny {b}', w, pair['name'], 'L'], room)
            check(len(index) == len(labels) == 13, room)
            cursor = index[0]['offset']
            for k in range(3):
                block = base / f'block{k}'
                folder = block / w
                counts['blocks'] += 1
                clips = json.loads((block / 'clips.json').read_text())
                rows = table(folder / 'measured.csv')
                body = np.load(folder / 'body.npy', mmap_mode='r')
                cloth = np.load(folder / 'cloth.npy', mmap_mode='r')
                check(body.shape == (len(rows), 68558, 3) and cloth.shape == (len(rows), n, 3), folder)
                check(body.dtype == cloth.dtype == '<f4', folder)
                for name, (first, length) in clips.items():
                    key = b, w, name
                    entry = index.pop(0)
                    label = labels.pop(0)
                    meta = catalog.pop(key)
                    result = results.pop(key)
                    check(entry == dict(name=name, block=k, first=first, count=length, offset=cursor), key)
                    check(label[0] == name and list(map(int, label[2:4])) == [length, first], key)
                    check(meta['stream'] == f'{b}/{w}/sf7.bin' and int(meta['offset']) == cursor, key)
                    for r in (meta, result):
                        check(r['size'] == 'L' and [int(r[x]) for x in ('block','first','frames')]
                              == [k, first, length], key)
                    check((result['variant'] in ('contact', 'line')) == hybrid, key)
                    check(all(rows[i]['clip'] == name and int(rows[i]['frame']) == i
                              for i in range(first, first + length)), key)
                    if compare:
                        raw = np.memmap(stream, dtype='<f4', mode='r', offset=cursor,
                                        shape=(length, 68558 + n, 3))
                        for a, part in ((body, raw[:, :68558]), (cloth, raw[:, 68558:])):
                            check(np.array_equal(a[first:first+length], part), (key, a.filename))
                        del raw, part
                    cursor += length * (68558 + n) * 12
                    counts['clips'] += 1
                    counts['frames'] += length
                    counts['hybrid_clips'] += int(hybrid)
                    counts['hybrid_frames'] += length * hybrid
                    for mode in (['reference', 'live', 'replay'] if hybrid else ['reference']):
                        row = gpu.pop(key + (mode,))
                        check(length == int(row['frames']) == int(row['valid_gpu']), (key, mode))
                        counts['runs'] += 1
                        counts['gpu_ticks'] += length
            check(not index and not labels and cursor == stream.stat().st_size, stream)
    check(not any((pairs, results, catalog, gpu)), 'unexpected rows')
    return counts


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--root', type=Path, default=ROOT / 'Artifacts/BakedWardrobe')
    args.add_argument('--full', action='store_true', help='stream every SHA-256 and compare all frames')
    args.add_argument('--frames', action='store_true', help='compare all frames only in addition to quick checks')
    args.add_argument('--snapshot', type=Path, help='create a separate candidate inventory, no verification')
    opt = args.parse_args()
    if opt.snapshot:
        snapshot(opt.root, opt.snapshot)
        return
    stats = verify_files(opt.root, opt.full)
    stats.update(verify_matrix(opt.root / MATRIX, opt.full or opt.frames))
    print(json.dumps(dict(sha256='all' if opt.full else 'small', frame_arrays=opt.full or opt.frames,
                          **stats), indent=2))


if __name__ == '__main__':
    main()
