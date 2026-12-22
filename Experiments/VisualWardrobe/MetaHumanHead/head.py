"""Создание и повторное открытие тестовой головы через MetaHuman Creator."""
import os
from contextlib import contextmanager

import unreal as ue

ROOT = os.environ.get("TRP_MHC_ROOT", "/Game/TRPGenerated/MetaHuman")
NAME = os.environ.get("TRP_MHC_NAME", "MHC_Mira25")
CHARACTER = f"{ROOT}/{NAME}"
HEAD = CHARACTER + "_Head"
RIG_ROOT = ROOT + "/FullRig"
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


def export_head(character, folder):
    path = f"{folder}/{NAME}_Head"
    if assets.does_asset_exist(path):
        raise RuntimeError(f"Сетка уже существует: {path}")
    params = ue.MetaHumanGeometryExportParams()
    params.project_path = folder
    params.head_skeletal_mesh = True
    params.body_skeletal_mesh = False
    params.full_body_skeletal_mesh = False
    params.overwrite_existing_assets = False
    ue.MetaHumanCharacterExportBlueprintLibrary.export_geometry(character, params)
    save(ue.load_asset(path))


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

        export_head(character, ROOT)
    save(character)
    ue.log(f"TRP_HEAD_SAVED {CHARACTER} {HEAD}")


def full_rig(character):
    return character.get_editor_property("bHasFaceDNABlendshapes")


def bind():
    character = ue.load_asset(CHARACTER)
    head = ue.load_asset(f"{RIG_ROOT}/{NAME}_Head")
    if not full_rig(character) or not isinstance(head, ue.SkeletalMesh):
        raise RuntimeError("Нужны Full Rig и его экспорт Geometry")
    data, = [item for item in head.get_editor_property("asset_user_data")
             if item and item.get_class().get_name() == "DNAAssetUserData"]
    ue.log(f"TRP_DNA_BEFORE {data.get_editor_property('DNAAsset')}")
    folder = RIG_ROOT + "/DNA"
    path = f"{folder}/{NAME}_Head"
    if not assets.does_asset_exist(path):
        params = ue.MetaHumanDNAExportParams()
        params.project_path = folder
        params.dna_head = True
        params.dna_body = False
        params.overwrite_existing_assets = False
        ue.MetaHumanCharacterExportBlueprintLibrary.export_dna(character, params)
        save(ue.load_asset(path))
    dna = ue.load_asset(path)
    post = ue.load_class(None, "/MetaHumanCharacter/Face/ABP_Face_PostProcess.ABP_Face_PostProcess_C")
    if not dna or not post:
        raise RuntimeError("Нет DNA или ABP_Face_PostProcess")
    data.set_editor_property("DNAAsset", dna)
    head.set_editor_property("PostProcessAnimBlueprint", post)
    save(head)
    ue.log("TRP_RIG_BOUND")


def rig():
    character = ue.load_asset(CHARACTER)
    if not isinstance(character, ue.MetaHumanCharacter):
        raise RuntimeError("Отсутствует исходный персонаж Миры")
    if full_rig(character):
        ue.log("TRP_FULL_RIG_PRESENT")
        return
    with editing(character):
        request = ue.MetaHumanCharacterAutoRiggingRequestParams()
        request.blocking = True
        request.report_progress = False
        request.rig_type = ue.MetaHumanRigType.JOINTS_AND_BLEND_SHAPES
        ue.log("TRP_FULL_RIG_REQUEST")
        creator.request_auto_rigging(character, request)
        if not full_rig(character):
            raise RuntimeError("Full Rig не получен. Персонаж не сохранён.")
        save(character)
    ue.log("TRP_FULL_RIG_SAVED")


def textures():
    character = ue.load_asset(CHARACTER)
    if not character or not full_rig(character):
        raise RuntimeError("Нужна Мира с Full Rig")
    if not character.has_high_resolution_textures:
        with editing(character):
            skin = character.skin_settings.copy()
            resolutions = skin.desired_texture_sources_resolutions
            size = next(x for x in ue.RequestTextureResolution if x.value == 4096)
            resolutions.face_albedo = size
            resolutions.face_normal = size
            skin.desired_texture_sources_resolutions = resolutions
            creator.commit_skin_settings(character, skin)
            request = ue.MetaHumanCharacterTextureRequestParams()
            request.blocking = True
            request.report_progress = False
            ue.log("TRP_TEXTURE_REQUEST")
            creator.request_texture_sources(character, request)
            if not character.has_high_resolution_textures or not full_rig(character):
                raise RuntimeError("Не получены текстуры. Персонаж не сохранён.")
            save(character)
    ue.log("TRP_TEXTURES_READY")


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
    ue.log(f"TRP_HEAD_READY {NAME} full_rig={full_rig(character)} assembly={assembly_name} age_target={age} landmarks={len(points)} "
           f"coefficients={len(coefficients)} textures={textures} "
           f"high_res={character.has_high_resolution_textures} "
           f"lods={lods} vertices={vertices} triangles={triangles} bones={component.get_num_bones()}")


if os.environ["TRP_HEAD_MODE"] == "create":
    create()
elif os.environ["TRP_HEAD_MODE"] == "rig":
    rig()
elif os.environ["TRP_HEAD_MODE"] == "textures":
    textures()
elif os.environ["TRP_HEAD_MODE"] == "bind":
    bind()
elif os.environ["TRP_HEAD_MODE"] in ("export", "export_bound"):
    character = ue.load_asset(CHARACTER)
    if not full_rig(character):
        raise RuntimeError("Сначала нужен Full Rig")
    with editing(character):
        export_head(character, RIG_ROOT)
    ue.log("TRP_RIG_HEAD_SAVED")
    if os.environ["TRP_HEAD_MODE"] == "export_bound":
        bind()
else:
    check()
