"""Подготовка редакторского MetaHuman из одного архива и проверка итогового Blueprint."""
import fcntl
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from zipfile import ZipFile

from PIL import Image
import numpy as np

import ue_lock
from verify import digest
from Natasha.inputs import extract_face

EDITOR = Path(__file__).resolve().parent / 'Natasha/editor.sh'


def describe(package):
    with ZipFile(package) as archive:
        entries = archive.namelist()
        if 'ArchiveContents.json' in entries or not {'Manifest.json', 'FileList.json'} <= set(entries):
            raise ValueError('Требуется один персонаж с Manifest.json и FileList.json')
        spec = json.loads(archive.read('Manifest.json'))
        files = [row['path'] for row in json.loads(archive.read('FileList.json'))['files']]
        if len(set(entries)) != len(entries) or sorted(entries) != sorted(files + ['Manifest.json', 'FileList.json']):
            raise ValueError('Содержимое архива не совпадает с FileList.json')
        for entry in files:
            if not re.fullmatch(r'[\w /.-]+', entry) or any(x in ('', '.', '..') for x in entry.split('/')):
                raise ValueError(f'Некорректный путь в архиве {entry!r}')
        details = spec['details']
        name = spec['name']
        if (spec['assetType'] != 'Character' or not details.get('bIsEditableCharacter')
                or details.get('numUniqueCharacters') != 1):
            raise ValueError('Нужен редактируемый MetaHuman Character с Full Rig')
        if (not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name) or not name.removeprefix('MHC_')
                or name + '.uasset' not in files):
            raise ValueError(f'Некорректное имя MetaHuman {name!r}')
        paths = spec['dependentPackages']
        if (not paths or PurePosixPath(paths[0]).name != name
                or spec['assetData']['objectPath'] != paths[0] + '.' + name
                or any(not p.startswith('/Game/') or '..' in p or '\\' in p for p in paths)):
            raise ValueError('Некорректные ссылки на пакеты MetaHuman')
        for key, path in spec.get('packageRedirects', {}).items():
            if key + '.uasset' not in files or path not in paths:
                raise ValueError(f'Неизвестное перенаправление {key}')
        return dict(name=name, engine=details['engineVersion'], files=len(files), sha256=digest(package))


def stage(folder, env, step, *args):
    print('UE', step, flush=True)
    cmd = [EDITOR, folder, step, *args]
    with ue_lock.unreal():
        process = subprocess.run(cmd, env={**os.environ, **env})
    if process.returncode:
        raise RuntimeError(f'Ошибка UE на шаге {step}, см. {folder}/*_{step}/editor.log')


def to_4096(image, channel, size=4096):
    """Цвет уменьшается в линейном пространстве, нормали как векторы с перенормировкой."""
    a = np.asarray(image, np.float32) / 255
    if channel == 'BaseColor':
        a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    else:
        a = a * 2 - 1
    a = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(a[..., c]), 'F')
                             .resize((size, size), Image.Resampling.LANCZOS)) for c in range(3)], -1)
    if channel == 'BaseColor':
        a = a.clip(0, 1)
        a = np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055)
    else:
        a /= np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-6)
        a = a * .5 + .5
    return Image.fromarray((a * 255 + .5).clip(0, 255).astype(np.uint8), 'RGB')


def prepare(package, out):
    meta = describe(package)
    name = meta['name']
    face = name.removeprefix('MHC_')
    root = '/Game/TRPGenerated/MetaHuman/Heads/H_' + meta['sha256'][:16]
    folder = out / 'head'
    folder.mkdir()
    env = dict(TRP_MHC_ROOT=root, TRP_MHC_NAME=name, TRP_MHC_PACKAGE=str(package))
    base = Path('Content') / root.removeprefix('/Game/')
    head = name + '_Head.uasset'
    sources = dict(character=base / (name + '.uasset'), rig=base / 'FullRig' / head,
                   dna=base / 'FullRig/DNA' / head, geometry=folder / 'head.bin')
    lock = out.parent / (base.name + '.lock')
    with lock.open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stage(folder, env, 'import')
        if not sources['rig'].exists():
            stage(folder, env, 'export')
        elif not sources['dna'].exists() or (folder / 'bind-required').exists():
            stage(folder, env, 'bind')
        stage(folder, env, 'geometry')
        stage(folder, env, 'grooms')
        extract_face(sources['character'], folder)
    for key, channel in [('color','BaseColor'), ('normal','Normal')]:
        source = folder / (channel + '.png')
        dest = source
        with Image.open(source) as image:
            if image.width != image.height:
                raise ValueError(f'Ожидается квадратная карта {channel}')
            meta[channel] = image.width
            image = image.convert('RGB')
            if image.width != 4096:
                image = to_4096(image, channel)
                dest = folder / (channel + '_4K.png')
                image.save(dest)
        sources[key] = dest
    meta['root'] = root
    meta['grooms'] = json.loads((folder / 'grooms.json').read_text())
    return face, sources, meta


def assemble(out, manifest):
    meta = manifest['package']
    name = meta['name']
    folder = manifest['editor']['material'].rsplit('/', 1)[0]
    suffix = manifest['profile']['id'] + '_' + name.removeprefix('MHC_')
    manifest['editor'].update(blueprint=folder + '/BP_Anny_' + suffix, mesh=folder + '/SM_Anny_' + suffix,
                              head=meta['root'] + '/FullRig/' + name + '_Head', pose='static')
    pending = out / 'assembly.json'
    pending.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    env = dict(TRP_MHC_ROOT=meta['root'], TRP_MHC_NAME=name, TRP_MANIFEST=pending.name)
    for step in ('assemble', 'check'):
        stage(out / 'head', env, step, out)
    manifest['editor']['verified'] = True
    pending.unlink()
