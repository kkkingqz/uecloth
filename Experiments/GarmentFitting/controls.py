"""Verify that Blender 5.3 reads the flat rest shape in this modifier stack."""
import bpy


def check(preprocess):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.gravity=(0,0,0)
    mesh=bpy.data.meshes.new('square')
    mesh.from_pydata([(0,0,0),(.1,0,0),(.1,.1,0),(0,.1,0)],[],[(0,1,2),(0,2,3)])
    obj=bpy.data.objects.new('fabric',mesh)
    scene.collection.objects.link(obj)
    obj.shape_key_add(name='Basis')
    key=obj.shape_key_add(name='Rest')
    for i in [1,2]:
        key.data[i].co.x=.05
    key.value=0
    obj.active_shape_key_index=0
    if preprocess:
        obj.modifiers.new('Keep rest data','WELD').merge_threshold=1e-7
    cloth=obj.modifiers.new('test','CLOTH')
    cloth.settings.rest_shape_key=key
    cloth.settings.mass=.03
    for frame in range(1,31):
        scene.frame_set(frame)
        verts=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices
        assert len(verts)==4
        width=(verts[1].co-verts[0].co).length*1000
        if frame in [1,10,30]:
            print('preprocess',preprocess,'frame',frame,'width_mm',width,flush=True)
        if frame==1:
            assert abs(width-100)<.001
    if preprocess:
        assert abs(width-50)<.01


check(False)
check(True)
