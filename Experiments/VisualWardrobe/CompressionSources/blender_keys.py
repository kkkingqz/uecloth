"""Blender, coordinates in metres. Evaluate and reload the nine native relative keys."""
from pathlib import Path
import sys
import time
import numpy as np
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import source, calibration, record, REGIONS, patch


def coords(obj):
    bpy.context.view_layer.update()
    mesh=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    v=np.empty((len(mesh.vertices),3),'f')
    mesh.vertices.foreach_get('co',v.ravel())
    return v.astype(float)*1000


def body(folder,b):
    start=time.perf_counter()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    x,f,w,depth,gap=source(folder,b)
    mesh=bpy.data.meshes.new('Anny_'+b)
    mesh.from_pydata((x*.001).tolist(),[],f.tolist())
    mesh.update()
    obj=bpy.data.objects.new(mesh.name,mesh)
    bpy.context.collection.objects.link(obj)
    obj.shape_key_add(name='Basis',from_mix=False)
    rest=coords(obj)
    np.testing.assert_allclose(rest,x,atol=.0001,rtol=0)
    config={}
    for j,zone in enumerate(REGIONS):
        ts=time.perf_counter()
        p=patch(rest,f,w[:,j],depth,gap,zone)
        k=calibration(rest,f,p)
        for i,label in enumerate(('press','side','edge')):
            key=obj.shape_key_add(name=zone+'_'+label,from_mix=False)
            data=rest.copy()
            data[p.ids]+=p.vectors[:,i]*[15.,12.,12.][i]
            key.data.foreach_set('co',np.asarray(data*.001,'f').ravel())
            key.value=0
        config[zone]=k
        obj[zone+"_weights15"]=(k/[15.,12.,12.]).tolist()
        print('KEYS',b,zone,time.perf_counter()-ts,flush=True)
    path=folder/'blender'/(b+'.blend')
    bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(path))
    obj=bpy.data.objects['Anny_'+b]
    keys=obj.data.shape_keys.key_blocks
    assert len(keys)==10
    np.testing.assert_array_equal(coords(obj),rest)
    for zone,k in config.items():
        ts=time.perf_counter()
        for i,label in enumerate(('press','side','edge')):
            keys[zone+'_'+label].value=k[i]/[15.,12.,12.][i]
        delta=coords(obj)-rest
        record(path.parent,b,zone,delta,k,ts,len(keys))
        for key in list(keys)[1:]:
            key.value=0
    print('BODY blender',b,time.perf_counter()-start,flush=True)


root=Path(sys.argv[sys.argv.index('--')+1])
(root/'blender').mkdir()
for b in 'SBT':
    body(root,b)
