"""Привязать к экспортированному Full Rig четыре выбранных в пакете элемента."""
import json
import os
from pathlib import Path
import re

import unreal as ue

root = '/Game/TRPGenerated/MetaHuman/Natasha'
character = ue.load_asset(root + '/MHC_Natasha')
head = ue.load_asset(root + '/FullRig/MHC_Natasha_Head')
instance = character.get_editor_property('internal_collection').get_default_instance()
slots = {'Hair', 'Eyebrows', 'Eyelashes', 'Peachfuzz'}
data = {}
for selection in instance.get_slot_selections():
    slot = str(selection.slot_name)
    if slot not in slots:
        continue
    item = re.search('Asset="([^"]+)"', selection.export_text()).group(1).split('.')[0]
    if not item.startswith('/MetaHumanCharacter/Optional/Grooms/Bindings/') or '/WI_' not in item:
        raise ValueError(item)
    path = ue.MetaHumanPaletteItemPath()
    path.import_text('(Item=' + selection.selected_item.export_text() + ')')
    bag = instance.get_instance_parameter_overrides(path)
    template = ue.load_asset(item.replace('/WI_', '/') + '_Binding')
    get = template.get_editor_property
    groom = get('groom')
    source = get('source_skeletal_mesh') or get('target_skeletal_mesh')
    name = root + '/Bindings/' + groom.get_name() + '_Natasha'
    if ue.EditorAssetLibrary.does_asset_exist(name):
        binding = ue.load_asset(name)
    else:
        binding = ue.GroomLibrary.create_new_groom_binding_asset_with_path(
            name, groom, head, get('num_interpolation_points'), source, get('matching_section'))
        assert binding and ue.EditorAssetLibrary.save_loaded_asset(binding, only_if_is_dirty=False)
    assert binding.get_editor_property('groom') == groom
    assert binding.get_editor_property('source_skeletal_mesh') == source
    assert binding.get_editor_property('target_skeletal_mesh') == head
    data[slot] = dict(binding=binding.get_path_name(), groom=groom.get_path_name(),
                      item=item, parameters=bag.export_text())
    ue.log(f'TRP_BOUND {slot} {binding}')

assert set(data) == slots
(Path(os.environ['TRP_NATASHA']) / 'grooms.json').write_text(json.dumps(data, indent=2))
ue.log('TRP_GROOM_OK')
