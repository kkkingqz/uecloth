"""Локальная сборка одного тела с подготовленным MetaHuman."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image
import numpy as np

from profile_input import validate, with_defaults
import ue_lock
from verify import digest, surface

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
TOOLS = LAB / 'SkinTexture/tools'
sys.path[:0] = [str(LAB / 'MetaHumanHead'), str(LAB / 'BodyVariants')]
import skin_maps
from fit_mira import CUT_CM
from compare import read_mesh, compose

ASSETS = Path('Content/TRPGenerated/MetaHuman')
MIRA = dict(character=ASSETS / 'MHC_Mira25.uasset', rig=ASSETS / 'FullRig/MHC_Mira25_Head.uasset',
            dna=ASSETS / 'FullRig/DNA/MHC_Mira25_Head.uasset', geometry=Path('Artifacts/makehuman104/head/head.bin'))
KIT = Path(os.getenv('KIT', 'Artifacts/VisualWardrobe/2026-12-20_14-34-25Z_Anny_S_B_T_Body_and_Garment_Texture_Transfer_v1/Body'))
TEMPLATE = Path(os.getenv('TRP_ANNY_BODY', 'Artifacts/makehuman104/body'))
SCIPY = Path(os.getenv('SF7_INPUTS', 'Artifacts/BakedWardrobe')) / '2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs'


def run(log, *args, marker=None, **env):
    print(log.stem, flush=True)
    with log.open('w') as stream:
        rc = subprocess.run(args, stdout=stream, stderr=subprocess.STDOUT,
                            env={**os.environ, **env}).returncode
    text = log.read_text(errors='replace')
    if rc or (marker and (marker not in text or any(e in text for e in
            (': Error:', 'Fatal error:', 'Critical error:', 'Ensure condition failed:')))):
        raise RuntimeError(f'Ошибка шага {log.stem}, журнал {log}\n{text[-1400:]}')


def skin(out, seed):
    tone = skin_maps.extract(out, MIRA['character'], CUT_CM)
    print('RGB шеи', tone)
    with tempfile.TemporaryDirectory(dir=out) as bake:
        run(out / 'bake.log', sys.executable, TOOLS / 'bake.py', KIT / 'Meshes/Anny_S.glb', '4096', bake)
        run(out / 'skin.log', sys.executable, TOOLS / 'gen.py', out / 'Anny_Body', bake, '256',
            marker='done 4096 body_only',
            KIT=str(KIT), BODY_ONLY='1', TRP_SKIN_SEED=str(seed), TONE_RGB=','.join(map(str, tone)))
    for name in ('Anny_Body_BaseColor', 'Anny_Body_Normal_DX', 'Anny_Body_Roughness', 'Mira_Color', 'Mira_Normal'):
        with Image.open(out / (name + '.png')) as im:
            im.verify()
            if im.size != (4096, 4096) or im.mode != ('L' if name.endswith('Roughness') else 'RGB'):
                raise ValueError(f'Неверный формат карты {name}')
    return tone


def editor(out, key, face='Mira', extended_uv=False):
    with ue_lock.unreal():
        run(out / 'editor.log', LAB / 'BodyVariants/editor.sh', out / 'Editor',
            marker='TRP_BODY_VARIANTS_COMPLETE', TRP_PROFILE_WEIGHT_BITS='16', TRP_RETARGET='0')
    folder = out / 'body' / key
    (v,), (pose,), inf, _ = read_mesh(out / 'Editor' / key / 'mesh.bin')
    rig = np.load(folder / 'bind_cm.npz')
    world, _ = compose(pose, rig['parents'])
    ref = np.load(folder / 'dense.npz')['vertices_cm']
    np.testing.assert_array_equal(v, ref.astype('f'))
    np.testing.assert_allclose(world, rig['world'], atol=5e-5, rtol=0)
    if inf['weights'].shape[1] != 12:
        raise ValueError('Ожидаются 12 входов весов UE для тела 2403')
    stamp, _, counter = out.name.partition('Z_Anny_CharacterGenerator')
    tag = ('' if face == 'Mira' else face + '_') + key + '_' + stamp.replace('-', '') + '_' + digest(out / 'request.json')[:8] + counter
    target = ASSETS / 'Anny/Generated' / tag
    target.mkdir(parents=True, exist_ok=False)
    try:
        with ue_lock.unreal():
            material_step(out, target, tag, face, extended_uv)
    except BaseException:
        # Пустой каталог от неудачного шага не нужен, сохранённые ресурсы остаются для разбора.
        if target.is_dir() and not any(target.iterdir()):
            target.rmdir()
        raise
    material = 'M_Anny' + face
    for file in [*out.glob('*.png'), Path(material)]:
        if not (target / (file.stem + '.uasset')).is_file():
            raise ValueError(f'Не сохранён ресурс {file.stem}')
    shutil.copyfile(out / f'Anny_{key}.bin', target / f'Anny_{key}.bin')
    return dict(material=f'/Game/TRPGenerated/MetaHuman/Anny/Generated/{tag}/{material}',
                influences=inf['weights'].shape[1], vertices=len(v), bones=len(world))


def material_step(out, target, tag, face, extended_uv):
    run(out / 'material.log', Path(os.environ['UE_ROOT']) / 'Engine/Binaries/Linux/UnrealEditor',
        Path('TRP.uproject').resolve(), '-run=pythonscript', f'-script={LAB}/MetaHumanHead/skin_material.py',
        '-nullrhi', '-nosound', '-unattended', '-nosplash', '-nop4', '-NoCrashDialog', '-stdout',
        '-FullStdOutLogOutput', '-NoLogTimes', '-NoZenAutoLaunch', '-ddc=(Local)',
        f'-LocalDataCachePath={Path.cwd()}/DerivedDataCache',
        '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False',
        marker='TRP_MIRA_MATERIAL_SAVED', TRP_MIRA_DATA=str(out), TRP_MIRA_VARIANT=tag, TRP_FACE_NAME=face,
        TRP_EXTEND_UV='1' if extended_uv else '0')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--editor', action='store_true')
    heads = parser.add_mutually_exclusive_group()
    heads.add_argument('--mhpkg', type=Path, help='Редактируемый персонаж MetaHuman, сборка Blueprint в UE')
    heads.add_argument('--natasha', type=Path, help='Каталог с head.bin и двумя картами лица Наташи')
    args = parser.parse_args()
    out = args.out
    # В request.json и manifest.json попадают и значения по умолчанию, чтобы повтор давал тот же результат.
    p = with_defaults(validate(json.loads(args.profile.read_text()), args.profile.stem))
    key = p['id']
    if not args.mhpkg and not args.natasha:
        # Прежний путь с Мирой собирает кожу прямо в 4096, это и записываем.
        p['skin_resolution'] = 4096
    (out / 'request.json').write_text(json.dumps(p, indent=2, ensure_ascii=False) + '\n')
    face, sources = 'Mira', MIRA
    cut = CUT_CM
    if args.mhpkg:
        import package_head
        from neck import cut_height
        face, sources, package = package_head.prepare(args.mhpkg.resolve(), out)
        cut = cut_height(MIRA['geometry'], sources['geometry'], CUT_CM)
        print('Срез шеи, см', cut)
    elif args.natasha:
        cut = 140.356
        face = 'Natasha'
        root = ASSETS / face
        sources = dict(character=root / 'MHC_Natasha.uasset', rig=root / 'FullRig/MHC_Natasha_Head.uasset',
                       dna=root / 'FullRig/DNA/MHC_Natasha_Head.uasset', geometry=args.natasha / 'head.bin',
                       color=args.natasha / 'Natasha_Face_BaseColor.png', normal=args.natasha / 'Natasha_Face_Normal.png')
    hashes = {k: digest(path) for k, path in sources.items()}
    if args.natasha and hashes['geometry'] != '3a4fa7657b362fb4b9e1a2b704d4672f1dd67c7624c02985e2de78fea67143df':
        raise ValueError('Нужен проверенный LOD0 Наташи для среза 140.356 см')
    if not args.mhpkg and not args.natasha and hashes['geometry'] != '5cfedc36e7d2d1bba830757230fde74571b64298e0f8fdc5647c5b4eed1b1351':
        raise ValueError('Нужен исходный LOD0 Миры из Body104')
    uv = {f: digest(KIT / f) for f in ('Meshes/Anny_S.glb', 'UV/Parts.png', 'UV/Parts.json')}
    shutil.copyfile(sources['geometry'], out / 'head.bin')
    run(out / 'body.log', os.getenv('TRP_ANNY_PYTHON', '.venv-anny/bin/python'), HERE / 'body.py',
        out, TEMPLATE, str(cut), PYTHONPATH=str(SCIPY),
        TRP_EXTEND_UV='1' if args.mhpkg else '0')
    info = json.loads((out / 'body.json').read_text())
    surface(out, key)
    if args.mhpkg or args.natasha:
        from head_skin import generate
        tone = generate(run, KIT, out, key, p['skin_seed'], face, sources['color'], sources['normal'],
                        p['skin_resolution'])
    else:
        tone = skin(out, p['skin_seed'])
    ue = editor(out, key, face, bool(args.mhpkg)) if args.editor or args.mhpkg else None
    files = {str(f.relative_to(out)): digest(f) for f in sorted(out.rglob('*'))
             if f.is_file() and f.suffix != '.log'}
    manifest = dict(profile=p, body=info, head=dict(name=sources['character'].stem, sha256=hashes),
                    surface=f'Anny_{key}.bin', neck_srgb=tone, uv_sha256=uv, editor=ue, sha256=files)
    if args.mhpkg:
        manifest['package'] = package
        package_head.assemble(out, manifest)
    pending = out / 'manifest.tmp'
    pending.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    pending.replace(out / 'manifest.json')
    if args.mhpkg:
        print('Blueprint', ue['blueprint'])
    print('Готово', out / 'manifest.json')


if __name__ == '__main__':
    main()
