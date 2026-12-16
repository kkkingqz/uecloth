"""Localise final self-intersections by nearest body point. Offline only."""
import sys,csv,json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from first_hit import load,trace,tree,skin,region

def evaluate(d):
    sel={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    for line in (d/'cases.txt').read_text().splitlines():
        key,m,name,test=line.split('|')
        r=sel[key]
        g=load(d,key,r)
        t=g['tri']
        f=g['faces']
        top=np.load(Path(r['avatar'])/'topology.npz')
        bone=np.take_along_axis(top['indices'],top['weights'].argmax(1)[:,None],axis=1).ravel()
        tags=np.array(list(map(region,top['labels'])))[bone]
        x,z=trace(d,key,m,name)
        q=x[-1]
        cloth=tree(q,t)
        body=skin(g,z[-1])
        surf=tree(body,f)
        pairs=[(a,b) for a,b in cloth.overlap(cloth) if a<b and set(t[a]).isdisjoint(t[b])]
        assert len(pairs)==json.loads((d/'ends'/(name+'.json')).read_text())['fold_bvh']
        uv=g['uv'][g['panels']]
        area=.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
        edges={tuple(e) for e in g['edges']}
        counts=dict.fromkeys(['hand','forearm','arm','neck','torso','other'],0)
        local=0
        for a,b in pairs:
            mid=q[t[[a,b]]].mean((0,1))
            p,_,k,_=surf.find_nearest(tuple(mid))
            nearest=f[k,np.argmin(np.linalg.norm(body[f[k]]-p,axis=1))]
            counts[tags[nearest]]+=1
            local+=any((min(i,j),max(i,j)) in edges for i in t[a] for j in t[b])
        ids=np.unique(pairs).astype(int)
        yield dict(case=r['case'],start=r['mode'],test=test,rep=name[-1],fold=len(pairs),local=local,
                   area_cm2=float(area[ids].sum()),**counts)

if __name__=='__main__':
    d=Path(sys.argv[sys.argv.index('--')+1])
    with (d/'folds.csv').open('w') as file:
        writer=None
        for row in evaluate(d):
            if not writer:
                writer=csv.DictWriter(file,row.keys(),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
