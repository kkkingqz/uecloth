#!/usr/bin/env python3
"""Создать переносимый .blend из готового каталога CharacterGenerator."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BLENDER = HERE / 'Blender'
FLATPAK = Path.home() / '.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender'


def checked_file(src, hashes, filename):
    path = src / filename
    if filename not in hashes or not path.is_file():
        raise ValueError(f'Отсутствует вход {filename}')
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != hashes[filename]:
            raise ValueError(f'Файл отличается от манифеста {filename}')


def plan(src, hair):
    data = json.loads((src / 'manifest.json').read_text())
    key = data['profile']['id']
    hashes = data['sha256']
    colors = [s.removesuffix('_Color.png') for s in hashes if s.endswith('_Color.png') and '/' not in s]
    if len(colors) != 1 or not all(re.fullmatch('[A-Za-z][A-Za-z0-9_]*', v) for v in (key, *colors)):
        raise ValueError('Не удалось определить имя тела и головы')
    face = colors[0]
    if data['surface'] != f'Anny_{key}.bin' or data['body']['version'] != 2403:
        raise ValueError('Требуется результат CharacterGenerator 2403')
    textures = ['Anny_Body_BaseColor.png', 'Anny_Body_Normal_DX.png', 'Anny_Body_Roughness.png',
                face + '_Color.png', face + '_Normal.png']
    for name in [data['surface'], *textures]:
        checked_file(src, hashes, name)
    grooms = {}
    if 'package' in data:
        if not (data.get('editor') or {}).get('verified'):
            raise ValueError('Не завершена проверка UE')
        if hair:
            grooms = data['package']['grooms']
    if grooms:
        checked_file(src, hashes, 'head.bin')
        if set(grooms) - {'Hair', 'Eyebrows', 'Peachfuzz', 'Eyelashes'}:
            raise ValueError('Неизвестный слот волос')
    return dict(src=str(src), key=key, face=face, textures=textures, grooms=grooms,
                fit=data['body']['fit'], surface=data['surface'])


def prepare_cards(job, work):
    cards = {}
    if job['grooms']:
        editor = HERE / 'Natasha/editor.sh'
        subprocess.run([editor, work, 'cards'], check=True)
        cards = json.loads((work / 'cards.json').read_text())
        for slot in sorted(job['grooms'].keys() - cards.keys()):
            print('Пропущено, нет карточек LOD0 и атласа для', slot, flush=True)
        refs = {}
        for entry in cards.values():
            source = entry['source']
            if source not in refs:
                folder = work / f'ref_{len(refs)}'
                folder.mkdir()
                subprocess.run([editor, folder, 'reference'], check=True,
                               env={**os.environ, 'TRP_GROOM_SOURCE': source})
                refs[source] = str(folder / 'reference.bin')
            entry['reference'] = refs[source]
    job['cards'] = cards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Каталог запуска или его manifest.json')
    parser.add_argument('output', nargs='?', type=Path, help='Новый файл .blend, по умолчанию в Artifacts')
    parser.add_argument('--no-hair', action='store_true', help='Пропустить волосы и брови, без запуска UE')
    args = parser.parse_args()
    src = args.source.resolve(strict=True)
    if src.is_file() and src.name == 'manifest.json':
        src = src.parent
    job = plan(src, not args.no_hair)
    exe = os.getenv('BLENDER') or shutil.which('blender') or str(FLATPAK)
    if not shutil.which(exe):
        raise FileNotFoundError('Укажите путь к Blender через переменную BLENDER')
    name = f"Anny_{job['key']}_{job['face']}.blend"
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d_%H-%M-%SZ')
    def check(dst):
        if dst.suffix != '.blend' or dst.exists() or dst.is_symlink():
            raise ValueError(f'Укажите новый файл .blend, путь занят или неверен {dst}')
        return dst
    # Путь проверяется до создания каталога журналов, чтобы ошибка не оставляла пустой каталог.
    if args.output:
        check(args.output.absolute())
    artifacts = ROOT / 'Artifacts/VisualWardrobe'
    artifacts.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f'{stamp}_Anny_Blender_', dir=artifacts)).resolve()
    print('Журналы', work, flush=True)
    dst = check(args.output.absolute() if args.output else work / name)
    dst.parent.mkdir(parents=True, exist_ok=True)
    plan_path = work / 'plan.json'
    plan_path.write_text(json.dumps(job, indent=2))
    prepare_cards(job, work)
    plan_path.write_text(json.dumps(job, indent=2))
    with tempfile.TemporaryDirectory(dir=dst.parent, prefix='.anny-') as tmp:
        candidate = Path(tmp) / name
        for step in ('create', 'check'):
            log = work / (step + '.log')
            cmd = [exe, '-b', '--factory-startup', '--disable-autoexec', '-t', '2']
            if step == 'check':
                cmd.append(candidate)
            cmd += ['--python-exit-code', '1', '--python', BLENDER / (step + '.py'), '--', work, candidate]
            print('Blender', step, flush=True)
            with log.open('w') as stream:
                rc = subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT).returncode
            text = log.read_text(errors='replace')
            if rc or 'TRP_BLEND_OK' not in text:
                raise RuntimeError(f'Ошибка Blender, см. {log}\n{text[-1200:]}')
        # Публиковать только проверенный файл. Даже при параллельной записи старый файл останется.
        os.link(candidate, dst)
    print('Готово', dst)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
