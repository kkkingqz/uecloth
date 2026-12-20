"""Read fixed P0 and the five UE1.3 clothing captures. Generate texture-space inputs."""
import sys
import json
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from atlas import SIZE, guides, write

body_root, matrix, work = map(Path,sys.argv[1:])
patterns = Path('Patterns/Womenswear/garments')
for sub in ('Body','Garments','source','check'):
    (work/sub).mkdir()
active = {'W09','W21','W30','W44','W49'}


def store(name, xyz, f, uv, tf):
    assert np.isfinite(xyz).all() and np.isfinite(uv).all()
    assert np.array_equal(np.unique(f),np.arange(len(xyz)))
    assert f.shape == tf.shape and f.shape[1]==3
    corners = uv[tf]
    a,b = corners[:,1]-corners[:,0], corners[:,2]-corners[:,0]
    assert np.all(a[:,0]*b[:,1] > a[:,1]*b[:,0])
    np.savez(work/'source'/(name+'.npz'),xyz=xyz,faces=f,uv=uv.astype('f'),uv_faces=tf)


def bodies():
    ref = dict(np.load(body_root/'S/dense.npz'))
    for body in 'SBT':
        with np.load(body_root/body/'dense.npz') as src:
            for k in ('faces','uv_faces','uv'):
                np.testing.assert_array_equal(ref[k],src[k])
            with np.load(matrix/body/'rig.npz') as rig:
                for k in ('faces','uv_faces','uv','vertices_cm'):
                    np.testing.assert_array_equal(src[k],rig[k])
            store('Anny_'+body,src['vertices_cm']*.01,src['faces'],src['uv'],src['uv_faces'])
    u,t = ref['uv'],ref['uv_faces']
    graph = coo_matrix((np.ones(t.size),(t.ravel(),np.roll(t,-1,1).ravel())),shape=(len(u),len(u)))
    labels = connected_components(graph,directed=False)[1]
    # Label by minimum original corner index, independent of component numbering.
    mapping = {}
    for i in np.unique(t):
        mapping.setdefault(labels[i],int(i))
    names = ['head','mouth_cavity','torso_and_limbs','eye_cavity_R','hand_R','foot_R',
             'eye_cavity_L','hand_L','foot_L','eye_front_L','eye_back_L','eye_front_R','eye_back_R','tongue']
    keys = sorted(mapping,key=mapping.get)
    assert len(keys)==len(names)
    group = np.array([keys.index(i) for i in labels[t[:,0]]])
    guides(work/'Body/UV',ref['faces'],u,t,group,names)


def path_data(piece):
    points,cmd = [],[]
    for edge in piece['edges']:
        for op,*coords in edge['path']:
            points.extend(coords)
            if op=='move' and cmd:
                continue
            cmd.append({'move':'M','curve':'C','line':'L'}[op]+' '+' '.join(str(a) for p in coords for a in p))
    return np.array(points),' '.join(cmd)+' Z'


def pack(pieces):
    # No rotations, no mirroring. Try every shelf width in panel counts.
    limits = {}
    for name,piece in pieces.items():
        p,_ = path_data(piece)
        limits[name]=(p.min(0),p.max(0))
    order=sorted(pieces,key=lambda k:-(limits[k][1]-limits[k][0])[1])
    margin=32.
    best=0.
    for count in range(1,len(order)+1):
        rows=[order[i:i+count] for i in range(0,len(order),count)]
        sizes=[np.stack([limits[k][1]-limits[k][0] for k in row]) for row in rows]
        height=sum(s[:,1].max() for s in sizes)
        scale=min([(SIZE-(len(rows)+1)*margin)/height]+
                  [(SIZE-(len(s)+1)*margin)/s[:,0].sum() for s in sizes])
        if scale<=best:
            continue
        best=scale
        y=(SIZE-(len(rows)-1)*margin-height*scale)/2
        result={}
        for row,s in zip(rows,sizes,strict=True):
            x=(SIZE-(len(s)-1)*margin-s[:,0].sum()*scale)/2
            for k,width in zip(row,s[:,0],strict=True):
                result[k]=np.array([x,y])-scale*limits[k][0]
                x+=width*scale+margin
            y+=s[:,1].max()*scale+margin
    assert best>0
    return best,result


def garment(code):
    data=json.loads((patterns/(code+'.json')).read_text())
    pieces=data['sizes']['L']['pieces']
    scale,offsets=pack(pieces)
    record=dict(code=code,name=data['name'],size='L',resolution=SIZE,px_per_mm=scale,
                captured=code in active,parts={})
    layout=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" viewBox="0 0 {SIZE} {SIZE}">']
    for k,piece in pieces.items():
        coords,path=path_data(piece)
        xy=coords*scale+offsets[k]
        assert xy.min()>=31.99 and xy.max()<=SIZE-31.99
        record['parts'][k]=dict(origin_px=offsets[k].tolist(),fabric=piece['fabric'],grain=piece['grain'])
        x,y=offsets[k]
        layout.append(f'<path id="{k}" d="{path}" transform="translate({x} {y}) scale({scale})" '
                      f'fill="none" stroke="black" stroke-width="{2/scale}"/>')
    layout.append('</svg>')
    folder=work/'Garments/Layouts'
    folder.mkdir(exist_ok=True)
    (folder/(code+'_L.svg')).write_text('\n'.join(layout)+'\n')
    if code not in active:
        return record
    names=list(pieces)
    ref=dict(np.load(matrix/'S'/(code+'.npz')))
    f,t=ref['f'],ref['tri'][:,::-1]
    np.testing.assert_array_equal(ref['labels'][t],f)
    assert set(ref['panel'])==set(names)
    part=np.array([names.index(k) for k in ref['panel']])
    assert (part[t]==part[t[:,:1]]).all()
    xy=ref['uv']*scale+np.stack([offsets[k] for k in names])[part]
    uv=xy/[SIZE,-SIZE]+[0,1]
    guides(work/'Garments/UV'/code,f,uv,t,part[t[:,0]],names)
    # Retain explicit UV correspondence in UE1.3 cloth triangle order.
    with (work/'Garments/UV'/code/'corners.csv').open('w') as stream:
        stream.write('point,panel,x_mm,y_mm,u,v\n')
        for i in t.ravel():
            stream.write(f"{ref['labels'][i]},{ref['panel'][i]},{ref['uv'][i,0]:.8f},{ref['uv'][i,1]:.8f},{uv[i,0]:.9f},{uv[i,1]:.9f}\n")
    for body in 'SBT':
        root=matrix/body
        with np.load(root/(code+'.npz')) as mesh:
            for k in ('f','tri','labels','panel','uv'):
                np.testing.assert_array_equal(ref[k],mesh[k])
        index=json.loads((root/'block0/clips.json').read_text())['stand'][0]
        xyz=np.load(root/'block0'/code/'cloth.npy',mmap_mode='r')[index]
        store(f'{code}_L_Anny_{body}',xyz,f,uv,t)
    return record


bodies()
items=[garment(f'W{k:02}') for k in range(1,56) if k not in (13,40)]
write(work/'Garments/layouts.json',items)
