"""Convert the saved outer surface and contact tool into a self-contained Blender animation."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cylinder import FRAMES, cuff

root = Path.cwd()
cases = sys.argv[sys.argv.index("--") + 1 :]
prefix = "elastic-" if "pressure_soft" in cases else ""
out = root / (prefix + "cylinder.blend")
labels = {
    "pressure_locked": "RIGID   /   CONTROL",
    "volume_elastic": "VELLUM   /   SOFT BODY",
    "pressure_elastic": "PRESSURE   /   K 100",
    "pressure_soft": "PRESSURE   /   K 10",
    "volume_driven": "VELLUM   /   SOFT BODY",
    "pressure_driven": "VELLUM   /   PRESSURE",
    "otis_driven": "OTIS   /   OUTWARD",
    "otis_inward": "OTIS   /   INWARD",
    "pressure_local": "PRESSURE   /   LOCAL",
}
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = FRAMES
scene.render.fps = 60
scene.render.engine = "CYCLES"
scene.cycles.samples = 6
scene.cycles.use_denoising = False
scene.render.resolution_percentage = 100
scene.render.resolution_x = 432 * len(cases)
scene.render.resolution_y = 756
scene.view_settings.view_transform = "Standard"
scene.world = bpy.data.worlds.new("Backdrop")
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.008, 0.016, 0.033, 1)
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Lens"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 0.161 * len(cases)
cam.location = (0, -1, 0.13)
cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()


def material(name, rgba, lit=True):
    m = bpy.data.materials.new(name)
    tree = m.node_tree
    tree.nodes.clear()

    def node(kind, *values, **kw):
        n = tree.nodes.new("ShaderNode" + kind)
        for k, v in kw.items():
            setattr(n, k, v)
        for inp, v in zip(n.inputs, values):
            if isinstance(v, bpy.types.NodeSocket):
                tree.links.new(v, inp)
            else:
                inp.default_value = v
        return n.outputs

    strength = 1.0
    if lit:
        normal = node("NewGeometry")["Normal"]
        dot = node("VectorMath", normal, (-0.6, -0.62, 0.5), operation="DOT_PRODUCT")["Value"]
        strength = node("Math", dot, 0.68, 0.4, operation="MULTIPLY_ADD", use_clamp=True)[0]
        ao = node("AmbientOcclusion", (1, 1, 1, 1), 0.012, samples=4)["AO"]
        strength = node(
            "Math",
            strength,
            node("Math", ao, 0.7, 0.3, operation="MULTIPLY_ADD")[0],
            operation="MULTIPLY",
        )[0]
    node("OutputMaterial", node("Emission", rgba, strength)[0])
    return m


def caption(text, x, z, col, size):
    bpy.ops.object.text_add(
        location=cam.rotation_euler.to_matrix() @ Vector((x, z, 0.15)), rotation=cam.rotation_euler
    )
    obj = bpy.context.object
    obj.data.body = text
    obj.data.align_x = "CENTER"
    obj.data.align_y = "CENTER"
    obj.data.size = size
    obj.data.materials.append(material(text, col, False))


metal = material("Rigid core", (0.40, 0.48, 0.6, 1))
skin = material("Tissue", (0.25, 0.81, 0.74, 1))
cloth = material("Cuff", (0.93, 0.36, 0.07, 1))


def cache(name, x, tri, mat, offset):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(x[0].tolist(), [], tri.tolist())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(tri), dtype=bool))
    obj = bpy.data.objects.new(name, mesh)
    obj.location.x = offset
    scene.collection.objects.link(obj)
    mesh.materials.append(mat)
    obj.shape_key_add(name="Rest")
    for i in range(1, len(x)):
        key = obj.shape_key_add(name=str(i), from_mix=False)
        key.data.foreach_set("co", np.ascontiguousarray(x[i]).ravel())
        for j, v in ((i, 0.0), (i + 1, 1.0), (i + 2, 0.0)):
            key.value = v
            key.keyframe_insert(data_path="value", frame=j)


def geometry(case):
    data = np.load(root / case / "trajectory.npz")
    pts = data["positions"][..., [0, 2, 1]] * np.array([1, -1, 1], dtype="f")
    faces = cuff(0.049)[1]
    if case == "otis_inward":
        faces = faces[:, ::-1].copy()
    return pts[:, data["surface"]], data["tri"], pts[:, int(data["nskin"]) :], faces


for i, case in enumerate(cases):
    offset = (i - (len(cases) - 1) / 2) * 0.161
    body, tri, band, faces = geometry(case)
    cache(case, body, tri, skin, offset)
    cache(case + "_band", band, faces, cloth, offset)
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.0246, depth=0.184, location=(offset, 0, 0))
    bpy.context.object.data.materials.append(metal)
    caption(labels[case], offset, 0.115, (0.8, 0.88, 1, 1), 0.009)
caption(
    "TRP   /   SF6        +        CYLINDER   90 mm        /        CUFF   32 mm        +        60 Hz",
    0,
    -0.117,
    (0.55, 0.68, 0.85, 1),
    0.0085,
)
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(out))
bpy.ops.wm.open_mainfile(filepath=str(out))
s = bpy.context.scene
stats = {}
for case in cases:
    body, tri, band, faces = geometry(case)
    error = 0.0
    contacts = []
    for i in range(FRAMES):
        s.frame_set(i + 1)
        trees = []
        for name, x, f in [(case, body, tri), (case + "_band", band, faces)]:
            obj = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
            m = obj.data
            p = np.empty(x.shape[1:], dtype="f")
            m.vertices.foreach_get("co", p.ravel())
            ix = np.empty(f.shape, dtype="i")
            m.loops.foreach_get("vertex_index", ix.ravel())
            np.testing.assert_array_equal(f, ix)
            error = max(error, float(np.max(np.linalg.norm(x[i] - p, axis=1))) * 1000)
            trees.append(BVHTree.FromPolygons(p.tolist(), f.tolist(), all_triangles=True))
        contacts.append(len(trees[0].overlap(trees[1])))
    assert error < 0.001
    stats[case] = {"frames": FRAMES, "max_mm": error, "intersections": sum(c > 0 for c in contacts)}
(root / (prefix + "blender.json")).write_text(json.dumps(stats, indent=2) + "\n")
for i in (1, 45, 106):
    s.frame_set(i)
    s.render.filepath = str(root / f"{prefix}cuff-{i:03d}.png")
    bpy.ops.render.render(write_still=True)
s.render.image_settings.media_type = "VIDEO"
s.render.image_settings.file_format = "FFMPEG"
s.render.ffmpeg.format = "MPEG4"
s.render.ffmpeg.codec = "H264"
s.render.ffmpeg.constant_rate_factor = "HIGH"
s.render.filepath = str(root / (prefix + "cuff.mp4"))
bpy.ops.render.render(animation=True)
clip = bpy.data.movieclips.load(s.render.filepath)
assert clip.frame_duration == FRAMES and clip.fps == 60
