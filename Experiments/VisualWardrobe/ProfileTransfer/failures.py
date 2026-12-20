"""At each failed clip isolate volume self-contact and skin weighting errors."""
from collections import Counter
import ctypes as ct
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import csr_matrix

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Reserve'))
from motion import correction,read_body_mesh,compose,drive,skin_matrix,column,table
from report import read
from replay import restore


def pairs(lib,f,v,g,p):
    hits=np.empty((8192,2),'i')
    n=lib.locate_pairs(len(f),f,v,len(g),g,p,len(hits),hits)
    assert 0<=n<=len(hits)
    return hits[:n].copy()


def measure(root,b,clip,lib):
    folder=root/b
    data=dict(np.load(folder/'joints.npz'))
    skin=dict(np.load(folder/'dense.npz'))
    rig=dict(np.load(folder/'topology.npz'),**dict(np.load(folder/'neutral.npz')))
    labels=rig['labels']
    reserve=dict(np.load(folder/'Reserve.npz'))
    pts,ref,weights,_=read_body_mesh(root/'Editor',b)
    base=dict(core=data['core_vertices_mm'],reserve=reserve['v'],skin=pts.astype(float)*10,
              coarse=rig['vertices_cm']*10,exact=skin['vertices_cm']*10)
    bone=dict(core=dict(indices=data['core_indices'],weights=data['core_weights']),reserve=reserve,
              skin=weights,coarse=rig,exact=skin)
    faces={k:np.ascontiguousarray(f,dtype='i') for k,f in dict(core=data['core_faces'],
           reserve=reserve['f'],skin=skin['faces'],coarse=rig['faces'],exact=skin['faces']).items()}
    mats={k:skin_matrix(dict(vertices_cm=v/10,labels=labels,indices=bone[k]['indices'],weights=bone[k]['weights']))
          for k,v in base.items()}
    s=np.load(root/'stencil.npz')
    refine=csr_matrix((s['weight'],s['ids'],s['start']),shape=(68558,13718))
    motion=drive(np.load(folder/(clip+'.npz'))['transform_cm'],rig['parents'],compose(ref,rig['parents']))[0]
    rows=[r for r in read(folder/'combined.csv') if r['clip']==clip]
    if any(int(r['skin_reserve']) for r in rows):
        # Isolate weight precision only. Hold read-back positions and FK fixed.
        idx=np.argsort(-skin['weights'],axis=1,kind='stable')[:,:8]
        top={k:np.take_along_axis(skin[k],idx,axis=1) for k in ('weights','indices')}
        tests={'editor':mats['skin']}
        for tag,w in [('top8',top),('full',skin)]:
            tests[tag]=skin_matrix(dict(vertices_cm=pts,labels=labels,indices=w['indices'],weights=w['weights']))
        records=[]
        cache={}
        for frame,t in enumerate(motion):
            token=t.tobytes()
            if token not in cache:
                shell=restore(data,'reserve',(mats['reserve']@column(t))*10,base['reserve'],t)
                variants={}
                for name,m in tests.items():
                    p=restore(data,'skin',(m@column(t))*10,base['skin'],t)
                    variants[name]=len(pairs(lib,faces['skin'],p,faces['reserve'],shell))
                cache[token]=variants
            assert cache[token]['editor']==int(rows[frame]['skin_reserve'])
            records.append(dict(body=b,clip=clip,frame=frame,**cache[token]))
        table(folder/'summary'/('weights_'+clip+'.csv'),records)
    def dominant(key,face):
        ids=faces[key][face]
        z=np.bincount(bone[key]['indices'][ids].ravel(),weights=bone[key]['weights'][ids].ravel())
        return labels[z.argmax()]
    for key,left,right in [('skin_reserve','skin','reserve'),('reserve_self','reserve','reserve'),
                           ('core_self','core','core'),('core_reserve','core','reserve')]:
        worst=max(rows,key=lambda r:int(r[key]))
        if not int(worst[key]):
            continue
        frame=int(worst['frame'])
        t=motion[frame]
        raw={k:(m@column(t))*10 for k,m in mats.items()}
        posed={k:restore(data,k,x.copy(),base[k],t) for k,x in raw.items()}
        if left=='skin':
            for layer in ('coarse','exact'):
                posed[layer]=correction(base[layer],rig,True)(posed[layer],t)
        for mode,points in [('combined',posed),('no_corrections',raw)]:
            variants=[('editor',left,points[left])]
            if left=='skin':
                variants.extend([('full_weights','exact',points['exact']),
                                 ('base_mesh','coarse',points['coarse']),
                                 ('subdivide_after_skinning','exact',refine@points['coarse'])])
            for variant,k,v in variants:
                hits=pairs(lib,faces[k],v,faces[right],points[right])
                if mode=='combined' and variant=='editor':
                    assert len(hits)==int(worst[key])
                counts=Counter((dominant(k,i),dominant(right,j)) for i,j in hits)
                yield dict(body=b,clip=clip,frame=frame,issue=key,correction=mode,skin=variant,
                           pairs=len(hits),bones=' '.join(f'{a}/{z}={n}' for (a,z),n in counts.most_common(3)))


def run(root):
    lib=ct.CDLL(str(root/'locate.so'))
    idx=np.ctypeslib.ndpointer(np.int32,2,flags='C_CONTIGUOUS')
    pos=np.ctypeslib.ndpointer(np.float64,2,flags='C_CONTIGUOUS')
    lib.locate_pairs.argtypes=[ct.c_int,idx,pos,ct.c_int,idx,pos,ct.c_int,idx]
    data=[]
    clips=root/'summary/clips.csv'
    if not clips.is_file():
        return
    for row in read(clips):
        if any(int(row[k+'_frames']) for k in ('skin_reserve','reserve_self','core_self','core_reserve')):
            data.extend(measure(root,row['body'],row['clip'],lib))
    if data:
        table(root/'summary/failures.csv',data)
    weights=[]
    for p in sorted(root.glob('*/summary/weights_*.csv')):
        trial=read(p)
        for name in ('editor','top8','full'):
            values=[int(r[name]) for r in trial]
            weights.append(dict(body=trial[0]['body'],clip=trial[0]['clip'],method=name,frames=len(values),
                                hit_frames=sum(v>0 for v in values),peak=max(values),total=sum(values)))
    if weights:
        table(root/'summary/weights.csv',weights)


if __name__=='__main__':
    run(Path.cwd())
