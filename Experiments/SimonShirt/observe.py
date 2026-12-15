"""Run the existing material diagnostic against the recorded meshes, with Simon landmarks."""
from pathlib import Path
import json,csv,sys,hashlib
import numpy as np
from mathutils.bvhtree import BVHTree
run,item,folder,out,code=map(Path,sys.argv[sys.argv.index('--')+1:])
mode=Path(run.name.split('_')[1])
src=item/'paths'
sk=np.load(folder/'skeleton.npz')
poses=np.fromfile(run/'bones.bin','f').reshape(721,-1,3,4)
def trace(name):
    v=np.memmap(run/(name+'.bin'),'f','r').reshape(721,-1,3)
    assert np.isfinite(v).all()
    return v
rigid,skin,x=map(trace,('rigid','body_1','trace_1'))
guide=x
case=out
g=np.load(src/'34.npz')
arm,wrist=[sk['labels'].tolist().index(k) for k in ('lowerarm01.L','wrist.L')]
axis=sk['heads'][wrist]-sk['heads'][arm]
axis/=np.linalg.norm(axis)
np.save(out/'cap.npy',np.fromfile(src/'34_contact.bin','f',len(sk['body']),offset=16))
pieces=json.loads((item/'assembled/cache/34/index.json').read_text())['simulation']['pieces']
tags7=np.full(len(g['tri']),'',dtype='U20')
def points(*names,bottom=False):
    ids=np.concatenate([np.arange(*pieces[k]) for k in names])
    if bottom:
        y=g['uv'][ids,1]
        ids=ids[np.isclose(y,y.max())]
    return np.unique(g['idx'][ids])
for k,(a,b) in pieces.items():
    tags7[((g['panels']>=a)&(g['panels']<b)).all(axis=1)]=k
assert (tags7!='').all()
def regions(hits):
    counts=dict(back_pairs=0,neck_pairs=0,front_pairs=0,arm_pairs=0,other_pairs=0)
    for i,j in hits:
        a,b=tags7[i],tags7[j]
        if a in ('stand','collar') and b in ('stand','collar'):key='neck'
        elif a==b=='back':key='back'
        elif all(k.startswith('front') for k in (a,b)):key='front'
        elif all(k.startswith(('sleeve','cuff')) for k in (a,b)):key='arm'
        else:key='other'
        counts[key+'_pairs']+=1
    return counts
src_text=code.read_text()
prefix=src_text[src_text.index('tri=g['):]
prefix=prefix.replace("ref=base if size=='30' else ","ref=base # ")
prefix=prefix.replace("fixed=set(map(tuple,np.load(folder/('skin_'+old[i]['first']+'.npy'))))","fixed=crossed(hard,body)")
prefix=prefix.replace("old[i]['first'].encode()","hashlib.sha256(rigid[i]).digest()+poses[i].tobytes()")
assert 'old[' not in prefix
if mode.name!='teagan':
    prefix=prefix[:prefix.index('cuff=rim[')]+"""cuff=points('cuff+',bottom=True)
hem=points('frontLeft','frontRight','back',bottom=True)
neck=points('stand')
assert len(cuff)>1 and len(hem)>1 and len(neck)>1
"""+prefix[prefix.index('bary=np.array'):]
prefix=prefix.replace('self=len(selfhit),','self=len(selfhit),**regions(selfhit),')
(out/'material_diagnostic.py').write_text(prefix)
exec(compile(prefix,str(out/'material_diagnostic.py'),'exec'))
