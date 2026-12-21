"""Сохраняем статическую посадку выбранной фигуры в размере L, перевязываем все её матрицы к MakeHuman."""
import sys
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'DressingCache'))
from package_io import Writer, Package, CODES, SETS, mapping, digest, sha


def rebind(origin, root, destination=None):
    src=Package(origin)
    stage=(destination or root)/'package'
    stage.mkdir()
    writer=Writer(stage)
    folder=root/'rigs'/src.body
    # Skip archived animation even while reading the source rig.
    with np.load(folder/'rig.npz') as rig:
        body={k:rig[k] for k in rig.files if not k.startswith('core_') and k not in ('lookup','transform_cm')}
    if str(body['body_id'])!=src.body:
        raise ValueError('Rig profile does not match the static placement')
    for prefix,name in [('guard','Reserve'),('gravity','basis')]:
        body.update({prefix+'_'+k:v for k,v in np.load(folder/(name+'.npz')).items()})
    old=src.get('body')
    for field in ('vertices_cm','faces','uv','uv_faces'):
        np.testing.assert_array_equal(body[field],old[field])
    body['stand_mm']=old['stand_mm']
    writer.add('body',body)
    wt=body['weights'].astype(float)
    wt/=wt.sum(1,keepdims=True)
    i,j=np.nonzero(wt)
    bones=csr_matrix((wt[i,j],(i,body['indices'][i,j])),shape=(len(wt),len(body['labels'])))
    for code in CODES:
        writer.add('item_'+code,src.get('item_'+code))
        data=src.get('fit_'+code).copy()
        maps={'skin':bones[data['load_ids']], 'cloth':mapping(data,'bind')@bones}
        for name,matrix in maps.items():
            np.testing.assert_allclose(matrix.sum(1),1.,atol=1.e-6)
            for field in ('data','indices','indptr','shape'):
                data[name+'_'+field]=np.asarray(getattr(matrix,field))
        writer.add('fit_'+code,data)
    for uid in SETS:
        writer.add('set_'+uid,src.get('set_'+uid))
    writer.finish(digest([sha(origin/'index.json'),sha(Path(__file__)),writer.files]),src.body)
    current=Package(stage)
    for uid in SETS:
        rig,layers,_=current.open(uid)
        np.testing.assert_array_equal(rig['labels'],body['labels'])
        assert current.index['keys'][uid]!=src.index['keys'][uid]
        for _,fit in layers:
            for name in ('skin','cloth'):
                assert mapping(fit,name).shape[1]==len(body['labels'])
        print(uid,current.index['keys'][uid])


if __name__=='__main__':
    rebind(*map(Path,sys.argv[1:]))
