"""Hython. Optional extras in the same Vellum solve, with no garment pins."""
from pathlib import Path
import json,sys
import numpy as np
import hou

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX/PatternShowcase'))
import coupled

cfg=json.loads(Path('../../case.json').read_text())
meta=dict(np.load('../../meta.npz'))
old=coupled.reinforce


def augment(data,cons,edges):
    old(data,cons,edges)
    pts=cons.points()
    attrs=[(a.name(),edges[0].attribValue(a)) for a in cons.primAttribs()]
    n=int(meta['n'])
    band=set(meta['band'])
    end=n+(meta["rings"].size if "rings" in meta else 0)
    counts={'belt':0,'loop':0,'waist':0}
    for prim in cons.prims():
        ix=[p.number() for p in prim.points()]
        kind=prim.attribValue('type')
        if not ix:
            continue
        if min(ix)>=n and max(ix)<end:
            counts['belt']+=1
            if cfg['mode']=='webbing':
                prim.setAttribValue('stiffness',float(1250. if kind=='distance' else .0001))
            else:
                prim.setAttribValue('stiffness',float(2.e8 if kind=='distance' else .003))
        elif max(ix)>=n:
            counts['loop']+=1
            prim.setAttribValue('stiffness',float(150000. if kind=='distance' else .0004))
        elif all(i in band for i in ix) and cfg['band']=='rib':
            counts['waist']+=1
            prim.setAttribValue('stiffness',float(1250. if kind=='distance' else .0001))
    for (i,j),(length,stiff) in zip(meta['pairs'],meta['extra']):
        edge=cons.createPolygon(is_closed=False)
        edge.addVertex(pts[int(i)])
        edge.addVertex(pts[int(j)])
        opening=np.linalg.norm(data['start'][i]-data['start'][j])
        for key,val in attrs:
            if key in ('restlength','trp_open'):
                val=float(opening)
            if key in ('restlengthorig','trp_flat'):
                val=float(length)
            if key=='stiffness':
                val=float(stiff)
            edge.setAttribValue(key,val)
        edges.append(edge)
    np.save('tape.npy',np.r_[np.load('tape.npy'),meta['extra'][:,0]])
    print('material',counts,len(meta['extra']),flush=True)


coupled.reinforce=augment


class Waist(coupled.Coupled):
    def configure_solver(self,op):
        super().configure_solver(op)
        if cfg['mode']=='formed':
            balance=op.node('dopnet1/forces/waist_placement')
            balance.parm('snippet').set(
                f'if (@ptnum >= {self.n}) {{ float w=1.-smooth(41.,62.,@Frame); '
                'v@force.y += 9.81*f@mass*w; v@force -= 24.*f@mass*v@v*w; }')
            balance.parm('activate').setExpression('$FF < 63',hou.exprLanguage.Hscript)

    def animate(self,inputs,settings,ids,t,x,fixed):
        parts,target,locked=super().animate(inputs,settings,ids,t,x,fixed)
        if cfg['quality']=='short':
            settings.update(niter=30,substeps=2,collisionsiter=4)
        if not cfg['friction']:
            settings.update(friction=0,selffriction=0,static_threshold=0.,dynamic_scale=0.)
        if cfg['rigid']:
            assert len(target)==121
            geo=coupled.acquire(*parts[0]).freeze()
            masses=np.array(geo.pointFloatAttribValues('mass'),'f')
            assert (masses[self.n:]>0).all()
            masses[:self.n]=0
            geo.setPointFloatAttribValuesFromString('mass',masses.tobytes())
            hou.session.static_rest=geo
            parts[0]=(coupled.code('rigid_support','g.merge(hou.session.static_rest)'),0)
            locked[:self.n]=True
        assert not locked[self.n:].any()
        return parts,target,locked


trial=Waist(cfg['code'],0)
coupled.run('strong_dense',trial)
