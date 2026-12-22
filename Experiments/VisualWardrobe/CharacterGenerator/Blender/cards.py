"""Экспорт доступных карточек из ресурсов выбранных Groom в отдельный каталог."""
import json
import os
from pathlib import Path
import re

import unreal as ue


def export(asset, dest):
    task = ue.AssetExportTask()
    task.object = asset
    task.filename = str(dest)
    task.automated = True
    task.prompt = False
    if dest.suffix == '.fbx':
        opts = ue.FbxExportOption()
        opts.set_editor_property('level_of_detail', False)
        opts.set_editor_property('collision', False)
        task.options = opts
    if not ue.Exporter.run_asset_export_task(task) or not dest.is_file() or not dest.stat().st_size:
        raise RuntimeError(f'Не удалось сохранить {dest} {task.errors}')


def main():
    out = Path(os.environ['TRP_HEAD_INPUTS'])
    plan = json.loads((out / 'plan.json').read_text())
    cards = {}
    for slot, entry in plan['grooms'].items():
        path = entry['groom'].split('.')[0]
        files = ue.EditorAssetLibrary.list_assets(path.rsplit('/', 1)[0], recursive=False)
        meshes = sorted(p for p in files if re.fullmatch(re.escape(path) + r'_CardsMesh_Group\d+_LOD0',
                                                          p.split('.')[0]))
        atlas = path + '_CardsAtlas_Attribute'
        if not meshes or not ue.EditorAssetLibrary.does_asset_exist(atlas):
            ue.log(f'TRP_NO_CARDS {slot}')
            continue
        binding = ue.load_asset(entry['binding'])
        if binding.get_editor_property('groom').get_path_name() != entry['groom']:
            raise ValueError(f'Другая привязка {slot}')
        source = binding.get_editor_property('source_skeletal_mesh')
        if not source:
            raise ValueError(f'Отсутствует исходная голова {slot}')
        export(ue.load_asset(atlas), out / f'{slot}.tga')
        for i, name in enumerate(meshes):
            export(ue.load_asset(name), out / f'{slot}_{i}.fbx')
        cards[slot] = dict(source=source.get_path_name(), groups=len(meshes))
    (out / 'cards.json').write_text(json.dumps(cards, indent=2))
    ue.log(f'TRP_CARDS_OK {cards}')


main()
