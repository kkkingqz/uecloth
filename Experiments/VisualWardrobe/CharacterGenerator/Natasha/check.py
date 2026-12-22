"""Повторное открытие результата и проверка иерархии на экземпляре в UE без графики."""
import json
import os
from pathlib import Path
import re

import unreal as ue

out = Path(os.environ['TRP_NATASHA'])
run = Path(os.environ['TRP_CHARACTER'])
manifest = json.loads((run / 'manifest.json').read_text())
fit = manifest['body']['fit']
folder = manifest['editor']['material'].rsplit('/', 1)[0]
path = folder + '/BP_Anny_B_Natasha'
actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
actor = actors.spawn_actor_from_class(ue.EditorAssetLibrary.load_blueprint_class(path),
                                      ue.Vector(), transient=True)
assert actor
try:
    skin, = actor.get_components_by_class(ue.StaticMeshComponent)
    face, = actor.get_components_by_class(ue.SkeletalMeshComponent)
    head = ue.load_asset('/Game/TRPGenerated/MetaHuman/Natasha/FullRig/MHC_Natasha_Head')
    assert face.get_skeletal_mesh_asset() == head
    assert face.get_attach_parent() == skin
    assert not face.get_editor_property('render_in_main_pass')
    assert head.get_editor_property('post_process_anim_blueprint')
    dna, = [a.get_editor_property('DNAAsset') for a in head.get_editor_property('asset_user_data')
            if a and a.get_class().get_name() == 'DNAAssetUserData']
    assert dna == ue.load_asset('/Game/TRPGenerated/MetaHuman/Natasha/FullRig/DNA/MHC_Natasha_Head')
    tx, ty, tz = fit['shift_cm']
    tr = face.get_world_transform()
    for x, y, z in ((0, 0, 0), (5, 7, 150), (-5, 2, 160)):
        s = fit['scale']
        expected = ue.Vector(ty-s*y, tx+s*x, tz+s*z)
        assert (tr.transform_location(ue.Vector(x, y, z))-expected).length() < .001
    mesh = skin.static_mesh
    assert skin.get_material(0) == ue.load_asset(manifest['editor']['material'])
    uv = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem).get_num_uv_channels(mesh, 0)
    tags = ue.EditorAssetLibrary.get_tag_values(mesh.get_path_name())
    ue.log(f'TRP_MESH {mesh} uv={uv} triangles={tags["Triangles"]}')
    assert uv >= 3 and int(tags['Triangles']) == fit['triangles']
    slots = json.loads((out/'grooms.json').read_text())
    grooms = actor.get_components_by_class(ue.GroomComponent)
    assert len(grooms) == len(slots) == 4
    for comp in grooms:
        binding = comp.get_editor_property('binding_asset')
        assert comp.get_attach_parent() == face and binding
        local = comp.get_world_transform()
        for point in (ue.Vector(), ue.Vector(2, 7, 153)):
            assert (local.transform_location(point) - tr.transform_location(point)).length() < .001, (name, local, tr)
        name, = [n for n, row in slots.items() if row['binding'] == binding.get_path_name()]
        asset = comp.get_editor_property('groom_asset')
        assert asset == binding.get_editor_property('groom') == ue.load_asset(slots[name]['groom'])
        assert binding.get_editor_property('target_skeletal_mesh') == head
        ue.log(f'TRP_GROOM {name} {asset} {binding}')
        if name == 'Hair':
            assert asset.get_name() == 'Hair_L_MessyClumps'
            mat = comp.get_material(1)
            values = dict(re.findall(r'(\w+)=([0-9.]+)', slots[name]['parameters']))
            for key, param in [('Melanin','hairMelanin'), ('Redness','hairRedness'),
                               ('Roughness','HairRoughness'), ('Lightness','LightAmount')]:
                value = ue.MaterialEditingLibrary.get_material_instance_scalar_parameter_value(mat, param)
                assert abs(value - float(values[key])) < 1e-5, (param, value)
finally:
    actors.destroy_actor(actor)
ue.log(f'TRP_CHECKED {path}')
