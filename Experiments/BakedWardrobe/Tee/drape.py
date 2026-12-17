"""Blender Cloth on a fixed P0 rest key, with a moving external collider."""
import sys
import time
from pathlib import Path
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Metric, norm, read_body, skinner, table
from start import tree, pairs, wrapped


def mesh(name, v, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata((v*.01).tolist(), [], faces.tolist())
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def coordinates(obj, n):
    data = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert len(data.vertices) == n
    points = np.empty((n,3), 'f')
    data.vertices.foreach_get('co', points.ravel())
    return points.astype(float)*100


def drape(p, out, k, clip, mode, frames):
    tic = time.monotonic()
    folder = out/k
    g = Metric(p)
    top, body = read_body(p/k)
    lift = clip=='arms_up'
    fixed = np.load(folder/('stand_fixed.npz' if lift else mode+'.npz' if clip=='stand' else clip+'_start.npz'))
    v, seed = fixed['skin'], fixed['shirt' if lift else 'start']
    if lift:
        apply = skinner(top, v)
        track = np.load(p/k/'arms_up.npz')['transform_cm']
        poses = np.array([apply(m) for m in track[:91]])
    index = 0 if clip=='stand' else 42 if clip=='half' else 90
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 60
    scene.gravity = (0,0,-9.81)
    avatar = mesh('Body', v, top['faces'])
    avatar.modifiers.new('Contact', 'COLLISION')
    avatar.collision.thickness_outer = .002
    avatar.collision.thickness_inner = .002
    shirt = mesh('Tee', seed, g.tri)
    shirt.shape_key_add(name='Basis')
    key = shirt.shape_key_add(name='G1')
    key.data.foreach_set('co', np.load(out/'shared_rest_m.npy').ravel())
    key.value = 0
    shirt.active_shape_key_index = 0
    shirt.modifiers.new('Keep rest data','WELD').merge_threshold = 1.e-9
    cloth = shirt.modifiers.new('Stock cloth', 'CLOTH')
    s = cloth.settings
    s.rest_shape_key = key
    s.quality = 8
    s.time_scale = .10
    s.mass = .06
    s.tension_stiffness = 3
    s.compression_stiffness = 3
    s.shear_stiffness = 1
    s.bending_stiffness = .03
    s.air_damping = 2
    cs = cloth.collision_settings
    cs.distance_min = .002
    cs.collision_quality = 5
    cs.use_collision = cs.use_self_collision = True
    cs.self_distance_min = .002
    cloth.point_cache.frame_end = frames
    history = []
    prev = seed
    label = mode+'_'+clip
    for frame in range(1, frames+1):
        points = v
        if lift:
            phase = min(90., (frame-1)/5)
            index = int(phase)
            points = poses[index]+(phase-index)*(poses[min(90,index+1)]-poses[index])
            avatar.data.vertices.foreach_set('co', (points*.01).astype('f').ravel())
            avatar.data.update()
        scene.frame_set(frame)
        np.testing.assert_allclose(coordinates(avatar, len(v)), points, rtol=0, atol=.00001)
        x = coordinates(shirt, len(seed))
        if frame == 1:
            np.testing.assert_allclose(x, seed, atol=.00001)
            data = shirt.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            ids = np.empty(g.tri.size, 'i')
            data.loops.foreach_get('vertex_index', ids)
            assert np.array_equal(ids.reshape(-1,3), g.tri) and s.rest_shape_key==key
        assert np.isfinite(x).all() and abs(x).max()<200
        if frame%10==0 or frame in [1,frames]:
            surf = tree(x, g.tri)
            peak, over, edges = g.limits(x)
            row = dict(frame=frame, source=index, hits=len(tree(points, top['faces']).overlap(surf)),
                       folds=len(pairs(surf,g.tri)), peak=round(float(peak),5), over=over, edges=edges,
                       p95_step_mm=round(float(np.percentile(norm(x-prev),95)*10),5),
                       max_step_mm=round(float(norm(x-prev).max()*10),5),
                       seconds=round(time.monotonic()-tic,3))
            history.append(row)
            print(k, label, *row.values(), flush=True)
        prev = x
    if clip == 'stand':
        joints = dict(zip(top['labels'], body['bone_heads_cm']))
        assert wrapped(g,x,joints)
    table(folder/(label+'.csv'), history)
    np.savez(folder/(label+'.npz'), shirt=x, skin=points, frame=index)


if __name__=='__main__':
    src, out, k, clip, mode, frames = sys.argv[sys.argv.index('--')+1:]
    drape(Path(src), Path(out), k, clip, mode, int(frames))
