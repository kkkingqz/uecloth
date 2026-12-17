"""Shared orthographic framing. Run in Blender. World geometry converted from cm to m."""
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector
import numpy as np


def add_views(folder):
    with np.load(folder/'neutral.npz') as body:
        heads = body['bone_heads_cm']
        floor = float(body['vertices_cm'][:, 2].min()) / 100
    with np.load(folder/'topology.npz') as top:
        joints = dict(zip(top['labels'], heads))
    scene = bpy.context.scene
    scene.render.resolution_x = scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.fps = 60
    target = Vector((0, 0, floor+1.05))
    views = {}
    directions = dict(front=(0, -1, 0), back=(0, 1, 0), left=(1, 0, 0),
                      right=(-1, 0, 0), front_left=(1, -1, 0))
    details = dict(axilla=('front_left', 'upperarm01.L'), elbow=('front', 'lowerarm01.L'),
                   chest=('left', 'spine01'), waist=('front', 'spine03'),
                   hip=('left', 'upperleg01.L'), knee=('left', 'lowerleg01.L'))
    for name in [*directions, *details]:
        angle, bone = details.get(name, (name, None))
        aim = Vector(joints[bone]/100) if bone else target
        direction = directions[angle]
        cam = bpy.data.cameras.new(name)
        cam.type = 'ORTHO'
        cam.ortho_scale = .6 if bone else 2.4
        obj = bpy.data.objects.new(name, cam)
        scene.collection.objects.link(obj)
        obj.location = aim+Vector(direction).normalized()*4
        obj.rotation_euler = (aim-obj.location).to_track_quat('-Z', 'Y').to_euler()
        bpy.context.view_layer.update()
        if name == 'front':
            scene.camera = obj
        views[name] = dict(follow=bone, world_from_camera_m=[list(row) for row in obj.matrix_world],
                           width_m=cam.ortho_scale, near_m=cam.clip_start, far_m=cam.clip_end)
    (folder/'views.json').write_text(json.dumps(views, indent=2)+'\n')


if __name__ == '__main__':
    out = Path(sys.argv[sys.argv.index('--')+1])
    for k in 'BST':
        bpy.ops.wm.read_factory_settings(use_empty=True)
        add_views(out/k)
        bpy.ops.wm.save_as_mainfile(filepath=str(out/k/'cameras.blend'), compress=True)
