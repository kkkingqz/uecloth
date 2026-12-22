"""Импорт одного редактируемого персонажа вместе с зависимостями через фабрику UE."""
import os
from pathlib import Path
import unreal as ue

root = os.environ['TRP_MHC_ROOT']
name = os.environ['TRP_MHC_NAME']
path = f'{root}/{name}'
if not ue.EditorAssetLibrary.does_asset_exist(path):
    task = ue.AssetImportTask()
    task.filename = os.environ['TRP_MHC_PACKAGE']
    task.destination_path = root
    task.destination_name = name
    task.automated = True
    task.replace_existing = False
    task.save = False
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    ue.log(f'TRP_IMPORTED {task.imported_object_paths}')

character = ue.load_asset(path)
if not isinstance(character, ue.MetaHumanCharacter):
    raise ValueError(f'Не удалось импортировать MetaHuman Character {path}')
rig = character.get_editor_property('bHasFaceDNABlendshapes')
ue.log(f'TRP_CHARACTER {character} full_rig={rig} high_res={character.has_high_resolution_textures}')
if not rig:
    raise ValueError('В пакете нет Full Rig. Подготовьте Joints and Blend Shapes в MetaHuman Creator.')
# Сохранение сетки, DNA и ссылки между ними — три отдельных записи UE.
# Восстановить связь при повторном запуске после прерванного экспорта.
mesh_path = f'{root}/FullRig/{name}_Head'
dna_path = f'{root}/FullRig/DNA/{name}_Head'
if ue.EditorAssetLibrary.does_asset_exist(mesh_path):
    mesh = ue.load_asset(mesh_path)
    dna = [data.get_editor_property('DNAAsset') for data in mesh.get_editor_property('asset_user_data')
           if data and data.get_class().get_name() == 'DNAAssetUserData']
    if (len(dna) != 1 or not dna[0] or dna[0].get_path_name().split('.')[0] != dna_path
            or not mesh.get_editor_property('post_process_anim_blueprint')):
        (Path(os.environ['TRP_HEAD_INPUTS']) / 'bind-required').touch()
ue.log('TRP_IMPORT_OK')
