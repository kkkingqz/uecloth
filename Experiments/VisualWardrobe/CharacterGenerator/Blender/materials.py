"""Материалы Blender для трёх UV-каналов сваренной поверхности и карточек волос."""
import math
import re

import bpy


def material(name, color, rough=.51):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    mat.diffuse_color = (*color, 1.)
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.location = (620, 120)
    bsdf.inputs['Base Color'].default_value = mat.diffuse_color
    bsdf.inputs['Roughness'].default_value = rough
    mat.node_tree.nodes.get('Material Output').location = (960, 130)
    return mat, bsdf


def node(mat, kind, x, y):
    item = mat.node_tree.nodes.new('ShaderNode' + kind)
    item.location = (x, y)
    return item


def texture(mat, path, uv, y, data=False):
    tex = node(mat, 'TexImage', -560, y)
    image = bpy.data.images.load(str(path), check_existing=True)
    if data:
        image.colorspace_settings.name = 'Non-Color'
    if not image.packed_file:
        image.pack()
    tex.image = image
    coords = node(mat, 'UVMap', -790, y)
    coords.uv_map = uv
    mat.node_tree.links.new(coords.outputs[0], tex.inputs[0])
    return tex.outputs['Color']


def skin(mat, bsdf, uv, color, normal, rough=None, y=180):
    link = mat.node_tree.links.new
    link(texture(mat, color, uv, y), bsdf.inputs['Base Color'])
    flip = node(mat, 'VectorMath', -240, y-350)
    flip.label = 'DirectX → OpenGL'
    flip.operation = 'MULTIPLY_ADD'
    flip.inputs[1].default_value = (1, -1, 1)
    flip.inputs[2].default_value = (0, 1, 0)
    link(texture(mat, normal, uv, y-350, True), flip.inputs[0])
    nm = node(mat, 'NormalMap', 40, y-350)
    nm.uv_map = uv
    link(flip.outputs[0], nm.inputs['Color'])
    link(nm.outputs[0], bsdf.inputs['Normal'])
    if rough:
        link(texture(mat, rough, uv, y-700, True), bsdf.inputs['Roughness'])


def eyes():
    mat, bsdf = material('Eyes', (.16, .088, .04), .27)
    link = mat.node_tree.links.new
    uv = node(mat, 'UVMap', -600, 100)
    uv.uv_map = 'Face'
    radius = node(mat, 'VectorMath', -400, 100)
    radius.operation = 'DISTANCE'
    radius.inputs[1].default_value = (.5, .5, 0)
    link(uv.outputs[0], radius.inputs[0])
    ramp = node(mat, 'ValToRGB', -140, 100)
    colors = ramp.color_ramp.elements
    colors[0].color = (.005, .004, .003, 1)
    colors[1].color = (.70, .66, .58, 1)
    for p, col in [(.046, (.006, .005, .004)), (.052, (.13, .067, .028)), (.112, (.065, .035, .015)),
                   (.127, (.021, .012, .009)), (.142, (.70, .66, .58))]:
        colors.new(p).color = (*col, 1)
    link(radius.outputs['Value'], ramp.inputs[0])
    link(ramp.outputs[0], bsdf.inputs['Base Color'])
    return mat


def character(paths):
    body, left = material('Anny', (.65, .39, .27))
    skin(body, left, 'Anny', *paths[:3])
    face, right = material('MetaHuman', (.65, .39, .27))
    skin(face, right, 'Face', *paths[3:])
    neck, left = material('Neck', (.65, .39, .27))
    skin(neck, left, 'Anny', *paths[:3])
    right = node(neck, 'BsdfPrincipled', 620, -930)
    right.inputs['Roughness'].default_value = .51
    skin(neck, right, 'Face', *paths[3:], y=-930)
    # Каждая карта нормалей использует касательные собственной развёртки.
    link = neck.node_tree.links.new
    attr = node(neck, 'Attribute', 520, 530)
    attr.attribute_name = 'FaceMix'
    curve = node(neck, 'MapRange', 760, 530)
    curve.interpolation_type = 'SMOOTHSTEP'
    mix = node(neck, 'MixShader', 1040, 100)
    link(attr.outputs['Fac'], curve.inputs['Value'])
    link(curve.outputs[0], mix.inputs[0])
    link(left.outputs[0], mix.inputs[1])
    link(right.outputs[0], mix.inputs[2])
    output = neck.node_tree.nodes.get('Material Output')
    output.location = (1290, 100)
    link(mix.outputs[0], output.inputs['Surface'])
    return body, face, material('Teeth', (.78, .72, .61))[0], eyes(), neck


def hair(slot, params, atlas, uv):
    # Приближённый оттенок по параметрам выбранного Groom.
    values = {k: float(v) for k, v in re.findall(r'(\w+)=([0-9.]+)', params)}
    red = values.get('Redness', .5)
    light = values.get('Lightness', .5) * math.exp(-4.5 * values.get('Melanin', .45))
    white = values.get('Whiteness', 0)
    color = tuple((1-white)*light*c + .8*white for c in (1., .7-.4*red, .45-.32*red))
    mat, bsdf = material(slot, color, values.get('Roughness', .55))
    split = node(mat, 'SeparateColor', -230, 160)
    scale = node(mat, 'Math', 60, 120)
    scale.operation = 'MULTIPLY'
    scale.inputs[1].default_value = 1.4
    scale.use_clamp = True
    link = mat.node_tree.links.new
    link(texture(mat, atlas, uv, 160, True), split.inputs[0])
    link(split.outputs[0], scale.inputs[0])
    link(scale.outputs[0], bsdf.inputs['Alpha'])
    mat.surface_render_method = 'DITHERED'
    return mat
