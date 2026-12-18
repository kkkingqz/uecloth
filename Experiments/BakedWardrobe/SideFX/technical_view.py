"""Shared Blender meshes, fabric and technical suit shaders. Import after resetting the scene."""

import bpy
import numpy as np


def shader(name):
    m = bpy.data.materials.new(name)
    tree = m.node_tree
    tree.nodes.clear()

    def node(kind, *values, **params):
        n = tree.nodes.new("ShaderNode" + kind)
        for k, v in params.items():
            setattr(n, k, v)
        for socket, v in zip(n.inputs, values):
            if isinstance(v, bpy.types.NodeSocket):
                tree.links.new(v, socket)
            else:
                socket.default_value = v
        return n.outputs

    return m, node


def paint(name, col):
    m, n = shader(name)
    n("OutputMaterial", n("Emission", (*col, 1), 1.0)[0])
    return m


def surface(name, base, detail, cloth):
    m, n = shader(name)

    def math(op, *args):
        return n("Math", *args, operation=op)[0]

    def mix(factor, a, b):
        return n("MixRGB", factor, a, b)[0]

    geo = n("NewGeometry")
    normal = geo["Normal"]
    key = n("VectorMath", normal, (-0.55, -0.45, 0.70), operation="DOT_PRODUCT")[1]
    fill = n("VectorMath", normal, (0.84, 0.25, 0.48), operation="DOT_PRODUCT")[1]
    rim = math("POWER", math("MAXIMUM", 0, fill), 3.0)
    power = math("MULTIPLY_ADD", math("MAXIMUM", 0, key), 0.78, 0.30)
    power = math("MULTIPLY_ADD", rim, 1.30, power)
    ao = n("AmbientOcclusion", (1, 1, 1, 1), 0.052 if not detail else 0.10, samples=2)["AO"]
    power = math("MULTIPLY", power, math("MULTIPLY_ADD", ao, 0.76, 0.24))
    attr = n("Attribute", attribute_name="pattern")["Vector"]
    u, _v, z = n("SeparateXYZ", attr)
    color = (*base, 1)
    if cloth:
        color = mix(math("LESS_THAN", z, 0.161), color, (0.63, 0.124, 0.036, 1))
        for h, width in [(0.12, 0.006), (0.157, 0.004), (0.945, 0.005), (0.959, 0.003)]:
            mask = math("LESS_THAN", math("ABSOLUTE", math("SUBTRACT", z, h)), width)
            color = mix(mask, color, (1.0, 0.71, 0.35, 1))
        stitch = math("LESS_THAN", math("ABSOLUTE", u), 0.009)
        color = mix(stitch, color, (0.67, 0.15, 0.042, 1))
    else:
        # Solid, opaque technical suit. Pattern coordinates are attached to the rest mesh.
        suit = math("LESS_THAN", z, 0.457)
        color = mix(suit, (0.53, 0.66, 0.74, 1), color)
        for axis in (z, u):
            grid = math(
                "LESS_THAN", math("ABSOLUTE", math("SINE", math("MULTIPLY", axis, 62.83185))), 0.066
            )
            color = mix(math("MULTIPLY", grid, suit), color, (0.15, 0.42, 0.51, 1))
        for h in (0.113, 0.414):
            band = math("LESS_THAN", math("ABSOLUTE", math("SUBTRACT", z, h)), 0.0032)
            color = mix(band, color, (0.28, 0.78, 0.77, 1))
    output = n("Emission", color, power)[0]
    if detail:
        x = n("SeparateXYZ", geo["Position"])[0]
        cut = math("LESS_THAN", x, -0.262)
        output = n("MixShader", cut, output, n("BsdfTransparent")[0])[0]
    n("OutputMaterial", output)
    return m


def mesh(name, v, f, m, pattern=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(v.tolist(), [], f.tolist())
    data.update()
    data.materials.append(m)
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    if pattern is not None:
        data.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
        a = data.attributes.new("pattern", "FLOAT_VECTOR", "POINT")
        a.data.foreach_set("vector", np.ascontiguousarray(pattern, "f").reshape(-1))
    return obj


def rect(name, x, z, w, h, m, y=-3):
    v = np.array([[x, y, z], [x + w, y, z], [x + w, y, z + h], [x, y, z + h]])
    return mesh(name, v, np.array([[0, 1, 2, 3]]), m)


def label(text, x, z, size, m, bold=False, align="LEFT"):
    font = bpy.data.curves.new(text, "FONT")
    font.font = fonts[int(bold)]
    font.size = size
    font.body = text
    font.align_x = align
    font.align_y = "CENTER"
    font.materials.append(m)
    obj = bpy.data.objects.new(text, font)
    obj.location = (x, -3.3, z)
    obj.rotation_euler.x = np.pi / 2
    bpy.context.scene.collection.objects.link(obj)
    return font


fonts = [
    bpy.data.fonts.load("/usr/share/fonts/truetype/ubuntu/Ubuntu-" + k + ".ttf") for k in ("R", "M")
]
