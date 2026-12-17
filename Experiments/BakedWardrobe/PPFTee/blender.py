"""Round trip PPF full or partial clips through evaluated Blender meshes in metres."""
import sys
from pathlib import Path
import bpy
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Slide'))
from model import Model, table, norm
from start import wrapped, tree, pairs


def mesh(name,points,tri):
    data=bpy.data.meshes.new(name)
    data.from_pydata(points.tolist(),[],tri.tolist())
    data.update()
    obj=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    return obj


def evaluate(p,a,v,k,case):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    m=Model(p,a,k)
    evaluate_mesh(m,v,k,case)


def evaluate_mesh(m,v,k,case):
    folder=v/case/k
    path=np.load(folder/'shirt_cm.npy')
    motion=np.load(m.folder/'arms_up.npz')['transform_cm']
    skin=np.load(v/k/'input.npz')['body']
    garment=mesh('Tee-A01',.01*path[0],m.g.tri)
    avatar=mesh('Anny-'+k,skin[0],m.tri)
    rows=[]
    back=[]
    for i,shirt in enumerate(path):
        j=max(0,i-30)
        avatar.data.vertices.foreach_set('co',skin[j].astype('f').ravel())
        avatar.data.update()
        garment.data.vertices.foreach_set('co',(.01*shirt).astype('f').ravel())
        garment.data.update()
        graph=bpy.context.evaluated_depsgraph_get()
        def get(obj,tri):
            data=obj.evaluated_get(graph).data
            points=np.empty(len(data.vertices)*3,'f')
            data.vertices.foreach_get('co',points)
            ids=np.empty(tri.size,'i')
            data.loops.foreach_get('vertex_index',ids)
            np.testing.assert_array_equal(ids.reshape(-1,3),tri)
            return points.reshape(-1,3).astype('d')*100
        y=get(avatar,m.tri)
        x=get(garment,m.g.tri)
        back.append(x)
        err=10*max(norm(x-shirt).max(),norm(y-skin[j]*100).max())
        assert err<.001
        cloth=tree(x,m.g.tri)
        rows.append(dict(index=i,frame=j,coordinate_error_mm=round(err,8),
                         wrapped=int(wrapped(m.g,x,m.joints(motion[j]))),
                         hits=len(tree(y,m.tri).overlap(cloth)),folds=len(pairs(cloth,m.g.tri))))
    table(folder/'blender.csv',rows)
    np.savez_compressed(folder/'blender_tee.npz',positions_cm=np.array(back,dtype='f'),
                        tri=m.g.tri,uv_cm=m.g.uv,frame=np.maximum(0,np.arange(len(back))-30))
    print(k,case,len(rows),'unwrapped',sum(1-r['wrapped'] for r in rows),
          'hits',sum(r['hits']>0 for r in rows),'folds',sum(r['folds']>0 for r in rows))

if __name__=='__main__':
    p,a,v,k,case=sys.argv[sys.argv.index('--')+1:]
    evaluate(Path(p),Path(a),Path(v),k,case)
