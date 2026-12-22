"""Повторное открытие собранной сцены в другом процессе Blender."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geometry


def check(work, candidate):
    assert Path(bpy.data.filepath).samefile(candidate)
    job = json.loads((work / 'plan.json').read_text())
    objects = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    body, = [obj for obj in objects if 'TRP_profile' in obj]
    assert body['TRP_profile'] == job['key'] and body['TRP_face'] == job['face']
    assert len(objects) == 1 + sum(row['groups'] for row in job['cards'].values())
    mesh = body.data
    xyz, faces, parts, uv, flags, head = geometry.surface(Path(job['src']) / job['surface'], job['fit'])
    assert len(mesh.vertices) == len(xyz) and len(mesh.polygons) == len(parts)
    assert len(mesh.loops) == faces.size and len(mesh.uv_layers) == 3
    for data, field, values in [(mesh.vertices, 'co', xyz), (mesh.loops, 'vertex_index', faces),
                                (mesh.polygons, 'material_index', parts),
                                (mesh.attributes['FaceMix'].data, 'value', flags[:, 0])]:
        result = np.empty(values.size, dtype=values.dtype)
        data.foreach_get(field, result)
        np.testing.assert_array_equal(result, values.ravel())
    for key, expected in [('Anny', uv), ('Region', flags), ('Face', head)]:
        result = np.empty(expected.size, dtype='f')
        mesh.uv_layers[key].data.foreach_get('uv', result)
        np.testing.assert_array_equal(result, expected.ravel())
    textures = set()
    for obj in objects:
        assert obj == body or obj.parent == body
        assert len(obj.data.polygons) and all(np.isfinite(obj.dimensions))
        for mat in obj.data.materials:
            for node in mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE':
                    image = node.image
                    assert image.packed_file and min(image.size) > 0
                    assert image.filepath.startswith('//textures/')
                    textures.add(image.name)
                if node.type in ('UVMAP', 'NORMAL_MAP'):
                    assert node.uv_map in obj.data.uv_layers
        print(obj.name, len(obj.data.vertices), len(obj.data.polygons), obj.dimensions[:])
    expected = set(job['textures']) | {slot + '.tga' for slot in job['cards']}
    assert textures == expected, (textures, expected)
    print('TRP_BLEND_OK', sorted(textures))


check(*map(Path, sys.argv[-2:]))
