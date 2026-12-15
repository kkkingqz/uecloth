"""Adapt the stage-five geometry diagnostic to the exact rigid surface recorded by the adapter."""
from pathlib import Path
import csv,sys,hashlib
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from route import points,route,norm
from prepare import write
run,cache,folder,out,code=map(Path,sys.argv[sys.argv.index('--')+1:])
kind=run.name.split('_')[1]
size='30' if kind=='tight' else '34'
src=Path((cache/'sources.txt').read_text().splitlines()[int(size=='30')])
sk=np.load(folder/'skeleton.npz')
poses=np.fromfile(run/'bones.bin','f').reshape(721,-1,3,4)
rigid=np.memmap(run/'rigid.bin','f','r').reshape(721,-1,3)
soft=np.memmap(run/'body_1.bin','f','r').reshape(721,-1,3)
cloth=np.memmap(run/'trace_1.bin','f','r').reshape(721,-1,3)
if kind=='guide':
    data=np.genfromtxt(run/'motion.csv',names=True,delimiter=',')[:721]
    line=route(points(sk,poses),data['takeup_mm'],data['indent_mm'])
    np.save(out/'route.npy',line)
    def test(x,tri,i):
        t=BVHTree.FromPolygons(x.tolist(),tri,all_triangles=True)
        hits=0
        for a,b in zip(line[i,:-1],line[i,1:]):
            if t.ray_cast(tuple(a),tuple(b-a),float(norm(b-a)))[0] is not None:hits+=1
        return hits
    faces=sk['faces'].tolist()
    garment=np.load(src/'34.npz')['tri'].tolist()
    rows=[]
    for i in range(721):
        rows.append(dict(frame=i,skin=test(soft[i],faces,i),cloth=test(cloth[i],garment,i)))
    write(out/'rail_hits.csv',rows)
# Only storage and reference surface differ from the previous diagnostics.
source=code.read_text()
prefix=source[source.index('tri=g['):]
prefix=prefix.replace("ref=base if size=='30' else ","ref=base # ")
prefix=prefix.replace("fixed=set(map(tuple,np.load(folder/('skin_'+old[i]['first']+'.npy'))))","fixed=crossed(hard,body)")
prefix=prefix.replace("old[i]['first'].encode()","hashlib.sha256(rigid[i]).digest()+poses[i].tobytes()")
assert 'old[' not in prefix
mode=Path(kind)
g=np.load(src/f'{size}.npz')
arm,wrist=[sk['labels'].tolist().index(k) for k in ('lowerarm01.L','wrist.L')]
axis=sk['heads'][wrist]-sk['heads'][arm]
axis/=np.linalg.norm(axis)
skin=soft
x=cloth
guide=cloth
np.save(out/'cap.npy',np.fromfile(cache/(size+'_contact.bin'),'f',len(sk['body']),offset=16))
case=out
(out/'material_diagnostic.py').write_text(prefix)
exec(compile(prefix,str(out/'material_diagnostic.py'),'exec'))
