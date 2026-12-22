"""Собрать статическую сцену в фоновом процессе Blender."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Matrix
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geometry
import materials


def character(scene, src, job):
    xyz, faces, parts, uv, flags, head = geometry.surface(src / job['surface'], job['fit'])
    mesh = bpy.data.meshes.new('Anny · MRA2')
    mesh.from_pydata(xyz.tolist(), [], faces.tolist())
    mesh.update()
    if mesh.validate(verbose=True):
        raise ValueError('Blender изменил геометрию при проверке')
    obj = bpy.data.objects.new(scene.name, mesh)
    obj['TRP_profile'] = job['key']
    obj['TRP_face'] = job['face']
    scene.collection.objects.link(obj)
    for name, values in [('Anny', uv), ('Region', flags), ('Face', head)]:
        layer = mesh.uv_layers.new(name=name, do_init=False)
        layer.data.foreach_set('uv', values.ravel())
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    weight = mesh.attributes.new('FaceMix', 'FLOAT', 'CORNER')
    weight.data.foreach_set('value', flags[:, 0].copy())
    mesh.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
    for mat in materials.character([src / name for name in job['textures']]):
        mesh.materials.append(mat)
    mesh.polygons.foreach_set('material_index', parts)
    for i, name in enumerate(['Body', 'Head', 'Teeth', 'Eyes', 'Neck']):
        ids = np.unique(faces[parts == i])
        obj.vertex_groups.new(name=name).add(ids.tolist(), 1., 'REPLACE')
    mesh.update()
    return obj


def add_cards(work, src, job, obj):
    target = geometry.face(src / 'head.bin')
    mappings = {}
    for slot, spec in job['cards'].items():
        ref = Path(spec['reference'])
        if ref not in mappings:
            mappings[ref] = geometry.transfer(geometry.face(ref), target)
        for i in range(spec['groups']):
            path = work / f'{slot}_{i}.fbx'
            bpy.ops.object.select_all(action='DESELECT')
            bpy.ops.wm.fbx_import(filepath=str(path))
            hair, = [o for o in bpy.context.selected_objects if o.type == 'MESH']
            mesh = hair.data
            coords = np.array([hair.matrix_world @ v.co for v in mesh.vertices])
            points = mappings[ref](coords, job['fit'], slot == 'Eyebrows')
            if not np.isfinite(points).all():
                raise ValueError(path)
            hair.matrix_world = Matrix.Identity(4)
            hair.name = path.stem
            hair.parent = obj
            mesh.vertices.foreach_set('co', points.ravel())
            mesh.materials.clear()
            mesh.uv_layers.active_index = 0
            mesh.uv_layers[0].active_render = True
            if i == 0:
                mat = materials.hair(slot, job['grooms'][slot]['parameters'], work / f'{slot}.tga',
                                     mesh.uv_layers[0].name)
            mesh.materials.append(mat)
            mesh.update()


def main(work, dest):
    job = json.loads((work / 'plan.json').read_text())
    src = Path(job['src'])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.name = f"Anny {job['key']} · {job['face']}"
    scene.world = bpy.data.worlds.new('Studio')
    scene.world.color = (.32, .32, .32)
    obj = character(scene, src, job)
    if job['cards']:
        add_cards(work, src, job, obj)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.shading.type = 'MATERIAL'
                space.overlay.show_overlays = False
                view = space.region_3d
                view.view_perspective = 'ORTHO'
                view.view_rotation = Euler((math.pi/2, 0, 0)).to_quaternion()
                view.view_distance = 1.65 * max(obj.dimensions)
                view.view_location = np.mean(obj.bound_box, axis=0)
    for image in bpy.data.images:
        if image.packed_file:
            image.filepath_raw = '//textures/' + image.name
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True, relative_remap=False)
    print('TRP_BLEND_OK', scene.name, len(obj.data.polygons))


main(*map(Path, sys.argv[-2:]))
