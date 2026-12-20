"""Blender batch export of the common Anny UV0 and re-import of both formats."""
from pathlib import Path
import sys
import bpy
import numpy as np

source, checks = map(Path, sys.argv[sys.argv.index('--')+1:])


def read_back(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if path.suffix == '.glb':
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        bpy.ops.wm.obj_import(filepath=str(path), forward_axis='NEGATIVE_Z', up_axis='Y')
    obj, = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    mesh = obj.data
    assert len(mesh.uv_layers) == 1 and len(mesh.materials) == 1
    assert mesh.materials[0].name == mat_name
    n = len(mesh.loops)
    assert n == 3 * len(mesh.polygons)
    co = np.empty((len(mesh.vertices), 3), 'f')
    mesh.vertices.foreach_get('co', co.ravel())
    world = np.array(obj.matrix_world)
    co = co @ world[:3, :3].T + world[:3, 3]
    indices = np.empty(n, 'i')
    mesh.loops.foreach_get('vertex_index', indices)
    uv = np.empty((n, 2), 'f')
    mesh.uv_layers.active.data.foreach_get('uv', uv.ravel())
    np.save(checks / (path.name + '.npy'), np.column_stack([co[indices], uv]))
    print('Imported', path.name, len(mesh.vertices), n)


for archive in sorted(source.glob('*.npz')):
    name = archive.stem
    output = checks.parent / ('Body' if name.startswith('Anny') else 'Garments') / 'Meshes'
    output.mkdir(exist_ok=True)
    mat_name = 'Anny_Body' if name.startswith('Anny') else name[:3] + '_L'
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with np.load(archive) as m:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(m['xyz'].tolist(), [], m['faces'].tolist())
        mesh.update()
        assert not mesh.validate()
        layer = mesh.uv_layers.new(name='UVMap')
        layer.data.foreach_set('uv', m['uv'][m['uv_faces']].ravel())
    mesh.polygons.foreach_set('use_smooth', np.ones(len(mesh.polygons), bool))
    mat = bpy.data.materials.new(name=mat_name)
    mat.diffuse_color = (1., 1., 1., 1.)
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (1., 1., 1., 1.)
    shader.inputs["Roughness"].default_value = .6
    mat.metallic = 0.
    mat.roughness = .6
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    glb = output / (name + '.glb')
    wavefront = output / (name + '.obj')
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format='GLB', export_yup=True,
                              export_texcoords=True, export_normals=True, export_tangents=True,
                              export_animations=False, export_skins=False)
    bpy.ops.wm.obj_export(filepath=str(wavefront), forward_axis='NEGATIVE_Z', up_axis='Y',
                          export_uv=True, export_normals=True, export_materials=True)
    read_back(glb)
    read_back(wavefront)
