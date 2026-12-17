"""Render the relocated Alembic cache in Blender. Two colours mark the UV split."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

scene = bpy.context.scene
(obj,) = scene.objects
assert obj.modifiers[0].type == "MESH_SEQUENCE_CACHE"
assert (scene.frame_start, scene.frame_end, scene.render.fps) == (1, 100, 60)
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 12
scene.cycles.use_denoising = False
scene.render.resolution_x, scene.render.resolution_y = 960, 540
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "Standard"
scene.world = bpy.data.worlds.new("Background")
scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.008, 0.016, 0.031, 1)

cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Orthographic"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 1.65
delta = Vector((0.62, -1.8, 1.44))
cam.location = Vector((0.135, 0.07, 0.29)) + delta
cam.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()

mat = bpy.data.materials.new("UV islands")
obj.data.materials.append(mat)
tree = mat.node_tree
tree.nodes.clear()


def shader(kind, *args, **settings):
    node = tree.nodes.new("ShaderNode" + kind)
    for key, value in settings.items():
        setattr(node, key, value)
    for socket, value in zip(node.inputs, args):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs


u = shader("SeparateXYZ", shader("TexCoord")["UV"])["X"]
right = shader("Math", u, 0.5, operation="GREATER_THAN")[0]
base = shader("MixRGB", right, (0.022, 0.63, 0.82, 1), (0.98, 0.36, 0.055, 1))[0]
wire = shader("Wireframe", 1.0, use_pixel_size=True)[0]
color = shader("MixRGB", wire, base, (0.009, 0.035, 0.062, 1))[0]
normal = shader("NewGeometry")["Normal"]
dot = shader("VectorMath", normal, (-0.56, -0.34, 0.75), operation="DOT_PRODUCT")["Value"]
strength = shader("Math", dot, 0.78, 0.25, operation="MULTIPLY_ADD", use_clamp=True)[0]
shader("OutputMaterial", shader("Emission", color, strength)[0])

for frame in (1, 2, 24, 48, 100):
    scene.frame_set(frame)
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(Path.cwd() / f"frame-{frame:03d}.png")
    bpy.ops.render.render(write_still=True)
if "--stills" not in sys.argv:
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = str(Path.cwd() / "preview.mp4")
    bpy.ops.render.render(animation=True)
    clip = bpy.data.movieclips.load(scene.render.filepath)
    assert tuple(clip.size) == (960, 540) and clip.frame_duration == 100 and clip.fps == 60
    print("Verified preview", clip.frame_duration, clip.fps)
