"""Сборка редакторского Blueprint с нейтральной поверхностью MRA2 и привязанными волосами."""
import json
import math
import re
import os
from pathlib import Path
from struct import iter_unpack, unpack

import unreal as ue


def arrays(path):
    with path.open('rb') as f:
        code, _, n, _, size, render, corners = unpack('<7i', f.read(28))
        assert code == 0x3241524d
        weld = unpack(f'<{render}i', f.read(4*render))
        triangles = list(iter_unpack('<3i', f.read(4*corners)))
        uv0, uv1 = (list(iter_unpack('<ff', f.read(8*render))) for _ in range(2))
        f.seek(64+20*n, 1)
        vertices = [(100*y, 100*x, 100*z) for x, y, z in iter_unpack('<3f', f.read(12*size))]
        f.seek(-8*render, 2)
        uv2 = list(iter_unpack('<ff', f.read(8*render)))
    normals = [[0., 0., 0.] for _ in vertices]
    for a, b, c in triangles:
        i, j, k = weld[a], weld[b], weld[c]
        x, y, z = vertices[i]
        u, v, w = vertices[k]
        p, q, r = vertices[j]
        u, v, w, p, q, r = u-x, v-y, w-z, p-x, q-y, r-z
        for h in (i, j, k):
            normals[h][0] += v*r - w*q
            normals[h][1] += w*p - u*r
            normals[h][2] += u*q - v*p
    for a in normals:
        length = math.hypot(*a)
        if length:
            for j in range(3):
                a[j] /= length
        else:
            a[2] = 1
    buffers = ue.GeometryScriptSimpleMeshBuffers()
    buffers.vertices = [ue.Vector(*vertices[h]) for h in weld]
    buffers.normals = [ue.Vector(*normals[h]) for h in weld]
    buffers.uv0 = [ue.Vector2D(*uv) for uv in uv0]
    buffers.uv1 = [ue.Vector2D(*uv) for uv in uv1]
    buffers.uv2 = [ue.Vector2D(*uv) for uv in uv2]
    buffers.triangles = [ue.IntVector(*t) for t in triangles]
    return buffers


def make_surface(path, material, file):
    mesh = ue.DynamicMesh()
    ue.GeometryScript_MeshEdits.append_buffers_to_mesh(mesh, arrays(file))
    opts = ue.GeometryScriptCreateNewStaticMeshAssetOptions()
    opts.enable_collision = False
    opts.enable_recompute_tangents = True
    asset, result = ue.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh, path, opts)
    ue.log('TRP_STATIC '+str(result))
    assert asset
    asset.set_material(0, material)
    assert ue.EditorAssetLibrary.save_loaded_asset(asset, only_if_is_dirty=False)
    return asset


def groom_color(folder, name, component, parameters):
    values = dict(re.findall(r'(\w+)=(-?[0-9.]+(?:[eE][-+]?[0-9]+)?|False|True)\b', parameters))
    # Отрицательные и экспоненциальные значения раньше молча пропускались, теперь передаются как есть.
    fields = {'Melanin': 'hairMelanin', 'Redness': 'hairRedness', 'Lightness': 'LightAmount',
              'Roughness': 'HairRoughness', 'Whiteness': 'WhiteAmount', 'bUseOmbre': 'Ombre',
              'bUseHighlights': 'Highlights'}
    if not values:
        return
    lib = ue.MaterialEditingLibrary
    tools = ue.AssetToolsHelpers.get_asset_tools()
    for slot in range(component.get_num_materials()):
        base = component.get_material(slot)
        key = f'MI_{name}_{slot}'
        path = folder + '/' + key
        if ue.EditorAssetLibrary.does_asset_exist(path):
            mat = ue.load_asset(path)
        else:
            mat = tools.create_asset(key, folder, ue.MaterialInstanceConstant,
                                     ue.MaterialInstanceConstantFactoryNew())
        lib.set_material_instance_parent(mat, base)
        available = {str(n).lower() for n in lib.get_scalar_parameter_names(base)}
        applied = {}
        for field, prop in fields.items():
            if field in values and prop.lower() in available:
                raw = values[field]
                val = float(raw == 'True') if raw in ('True','False') else float(raw)
                assert lib.set_material_instance_scalar_parameter_value(mat, prop, val)
                applied[prop] = val
        lib.update_material_instance(mat)
        assert ue.EditorAssetLibrary.save_loaded_asset(mat, only_if_is_dirty=False)
        component.set_material(slot, mat)
        ue.log(f'TRP_COLOR {key} {applied}')


def assemble():
    out = Path(os.environ['TRP_HEAD_INPUTS'])
    run = Path(os.environ['TRP_CHARACTER'])
    info = json.loads((run / os.environ.get('TRP_MANIFEST', 'manifest.json')).read_text())
    fit = info['body']['fit']
    material = ue.load_asset(info['editor']['material'])
    assert material and info['head']['name'] == os.environ['TRP_MHC_NAME']
    key = info['profile']['id']
    face_name = info['head']['name'].removeprefix('MHC_')
    suffix = f'Anny_{key}_{face_name}'
    folder = info['editor']['material'].rsplit('/', 1)[0]
    surface = folder + '/SM_' + suffix
    mesh = (ue.load_asset(surface) if ue.EditorAssetLibrary.does_asset_exist(surface)
            else make_surface(surface, material, run / info['surface']))
    ue.log('TRP_STATIC_SAVED '+str(mesh))
    head = ue.load_asset(os.environ['TRP_MHC_ROOT'] + '/FullRig/' + os.environ['TRP_MHC_NAME'] + '_Head')
    assert head and mesh.get_material(0) == material
    factory = ue.BlueprintFactory()
    factory.set_editor_property('parent_class', ue.Actor)
    # Повтор шага после сбоя: Blueprint этого запуска собирается заново.
    if ue.EditorAssetLibrary.does_asset_exist(folder + '/BP_' + suffix):
        ue.log('TRP_REBUILD_BLUEPRINT ' + folder + '/BP_' + suffix)
        assert ue.EditorAssetLibrary.delete_asset(folder + '/BP_' + suffix)
    bp = ue.AssetToolsHelpers.get_asset_tools().create_asset('BP_' + suffix, folder, ue.Blueprint, factory)
    assert bp
    subs = ue.get_engine_subsystem(ue.SubobjectDataSubsystem)
    lib = ue.SubobjectDataBlueprintFunctionLibrary
    root = subs.k2_gather_subobject_data_for_blueprint(bp)[0]

    def add(parent, cls, name):
        handle, msg = subs.add_new_subobject(ue.AddNewSubobjectParams(parent_handle=parent,
                                  new_class=cls, blueprint_context=bp))
        assert lib.is_handle_valid(handle), str(msg)
        assert subs.rename_subobject(handle, ue.Text(name))
        obj = lib.get_object_for_blueprint(lib.get_data(handle), bp)
        assert obj
        return handle, obj

    skin, comp = add(root, ue.StaticMeshComponent, 'Anny' + key)
    comp.set_static_mesh(mesh)
    anchor, face = add(skin, ue.SkeletalMeshComponent, face_name + 'Rig')
    face.set_skeletal_mesh_asset(head)
    face.set_editor_property('render_in_main_pass', False)
    face.set_editor_property('render_in_depth_pass', False)
    face.set_editor_property('cast_shadow', False)
    face.set_editor_property('visible_in_ray_tracing', False)
    face.set_forced_lod(1)
    # UE (x, y, z) -> Anny (x,-y,z) -> UE (-y,x,z), затем перенос в сантиметрах.
    sx, sy, sz = fit['shift_cm']
    face.set_editor_property('relative_location', ue.Vector(sy, sx, sz))
    face.set_editor_property('relative_rotation', ue.Rotator(yaw=90))
    face.set_editor_property('relative_scale3d', ue.Vector(*([fit['scale']]*3)))
    for name, row in json.loads((out/'grooms.json').read_text()).items():
        _, component = add(anchor, ue.GroomComponent, name)
        binding = ue.load_asset(row['binding'])
        assert binding.get_editor_property('target_skeletal_mesh') == head
        component.set_groom_asset(ue.load_asset(row['groom']))
        component.set_binding_asset(binding)
        groom_color(folder, name, component, row["parameters"])
    ue.BlueprintEditorLibrary.compile_blueprint(bp)
    assert ue.EditorAssetLibrary.save_loaded_asset(bp, only_if_is_dirty=False)
    ue.log('TRP_ASSEMBLED '+bp.get_path_name())


assemble()
