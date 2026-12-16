"""Locate first intersecting triangles for one repeat per combination."""
import csv,sys,json
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'GarmentRelease'))
from analyze import load,skin,trace

def tree(x,t):return BVHTree.FromPolygons(x.tolist(),t.tolist(),all_triangles=True)
def distance(tree,x):
    out=[]
    for p in x:
        a,n,_,d=tree.find_nearest(tuple(p))
        out.append(-10*d if np.dot(p-a,n)<0 else 10*d)
    return np.array(out)
def region(label):
    if label.startswith(('wrist','finger','thumb','hand','palm','metacarpal')):return 'hand'
    if label.startswith('lowerarm'):return 'forearm'
    if label.startswith('upperarm'):return 'arm'
    if label.startswith(('spine','pelvis')):return 'torso'
    if label.startswith(('neck','clavicle','shoulder')):return 'neck'
    return 'other'
def inspect(d):
    sel={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    for line in (d/'cases.txt').read_text().splitlines():
        key,m,name,test=line.split('|')
        if not name.endswith('_1'):continue
        r=sel[key]
        g=load(d,key,r)
        f=g['faces']
        t=g['tri']
        top=np.load(Path(r['avatar'])/'topology.npz')
        bone=np.take_along_axis(top['indices'],top['weights'].argmax(1)[:,None],axis=1).ravel()
        tags=np.array(list(map(region,top['labels'])))[bone]
        x,z=trace(d,key,m,name)
        raw=np.fromfile(d/(name+'.before'),'f').reshape(31,x.shape[1],3)
        record=json.loads((d/'observed'/(name+'.json')).read_text())
        for state,frame in [('raw',record['raw_hit']),('held',record['hit']),('end',330)]:
            if frame<0:continue
            v=tree(skin(g,z[frame]),f)
            q=raw[frame] if state=='raw' else x[frame]
            hits=v.overlap(tree(q,t))
            faces=np.unique([a for a,b in hits]).astype(int)
            vertices=np.unique(t[[b for a,b in hits]])
            inside=int((distance(v,q[vertices])<0).sum()) if len(vertices) else 0
            yield dict(label=name,state=state,frame=frame,pairs=len(hits),vertices=len(vertices),inside=inside,
                       **{k:int(np.sum((tags[f[faces]]==k).any(1))) for k in ('hand','forearm','arm','neck','torso','other')})
if __name__=='__main__':
    d=Path(sys.argv[sys.argv.index('--')+1])
    with (d/'first_hit.csv').open('w') as file:
        writer=None
        for row in inspect(d):
            if not writer:
                writer=csv.DictWriter(file,row.keys(),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
