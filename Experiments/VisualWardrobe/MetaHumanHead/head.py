"""Создание и повторное открытие тестовой головы через MetaHuman Creator."""
import os
from contextlib import contextmanager

import unreal as ue

ROOT = "/Game/TRPGenerated/MetaHuman"
NAME = "MHC_Mira25"
CHARACTER = f"{ROOT}/{NAME}"
HEAD = CHARACTER + "_Head"
PRESETS = "/MetaHumanCharacter/Optional/Presets/"
assets = ue.get_editor_subsystem(ue.EditorAssetSubsystem)
creator = ue.get_editor_subsystem(ue.MetaHumanCharacterEditorSubsystem)


@contextmanager
def editing(character):
    if not creator.try_add_object_to_edit(character):
        raise RuntimeError(f"Не удалось открыть {character}")
    try:
        yield
    finally:
        creator.remove_object_to_edit(character)


def save(asset):
    if not assets.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError(f"Не удалось сохранить {asset}")


def create():
    if any(assets.does_asset_exist(path) for path in (CHARACTER, HEAD)):
        raise RuntimeError("Ресурсы уже существуют. Для проверки запустите run.sh check")
    other = ue.load_asset(PRESETS + "Vivian")
    with editing(other):
        second = list(creator.get_face_model_coefficients(other))

    character = ue.AssetToolsHelpers.get_asset_tools().duplicate_asset(
        NAME, ROOT, ue.load_asset(PRESETS + "Jelena"))
    # У дубликата сохраняется имя пресета в будущей сборке Assembly.
    character.get_editor_property("assembly_settings").name_override = "Mira25"
    with editing(character):
        first = list(creator.get_face_model_coefficients(character))
        if not first or len(first) != len(second) or first == second:
            raise RuntimeError("Недоступны коэффициенты формы лица")
        blended = [0.75 * a + 0.25 * b for a, b in zip(first, second)]
        creator.set_face_model_coefficients(character, blended)
        creator.commit_face_state(character)
        skin = character.skin_settings
        skin.freckles.mask = ue.MetaHumanCharacterFrecklesMask.TYPE2
        skin.freckles.density = 0.18
        skin.freckles.strength = 0.28
        creator.commit_skin_settings(character, skin)
        assets.set_metadata_tag(character, "TRP.TargetAgeYears", "25")

        params = ue.MetaHumanGeometryExportParams()
        params.project_path = ROOT
        params.head_skeletal_mesh = True
        params.body_skeletal_mesh = False
        params.full_body_skeletal_mesh = False
        params.overwrite_existing_assets = False
        ue.MetaHumanCharacterExportBlueprintLibrary.export_geometry(character, params)
        head = ue.load_asset(HEAD)
        save(head)
    save(character)
    ue.log(f"TRP_HEAD_SAVED {CHARACTER} {HEAD}")


def check():
    character = ue.load_asset(CHARACTER)
    head = ue.load_asset(HEAD)
    if not isinstance(character, ue.MetaHumanCharacter) or not isinstance(head, ue.SkeletalMesh):
        raise RuntimeError("Нужны MetaHuman Character и Skeletal Mesh головы")
    age = assets.get_metadata_tag(character, "TRP.TargetAgeYears")
    assembly_name = character.get_editor_property("assembly_settings").name_override
    with editing(character):
        points = creator.get_face_landmarks(character)
        coefficients = creator.get_face_model_coefficients(character)
        textures = len(character.synthesized_face_textures)
        if not points or not coefficients or not textures or age != "25":
            raise RuntimeError("Проверьте форму, текстуры и возраст персонажа")

    component = ue.SkeletalMeshComponent()
    component.set_skeletal_mesh_asset(head)
    for bone in ("neck_01", "neck_02", "head", "FACIAL_C_FacialRoot"):
        if component.get_bone_index(bone) < 0:
            raise RuntimeError(f"Нет кости {bone}")
    tags = assets.get_tag_values(HEAD)
    lods = ue.SkeletalMeshEditorSubsystem.get_lod_count(head)
    vertices = int(tags["Vertices"])
    triangles = int(tags["Triangles"])
    if min(lods, vertices, triangles) <= 0:
        raise RuntimeError("Пустая сетка головы")
    ue.log(f"TRP_HEAD_READY {NAME} assembly={assembly_name} age_target={age} landmarks={len(points)} "
           f"coefficients={len(coefficients)} textures={textures} "
           f"high_res={character.has_high_resolution_textures} "
           f"lods={lods} vertices={vertices} triangles={triangles} bones={component.get_num_bones()}")


if os.environ["TRP_HEAD_MODE"] == "create":
    create()
else:
    check()
