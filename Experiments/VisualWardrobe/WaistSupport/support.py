"""Hython. Add only native Vellum constraints. No garment/body pin."""
from pathlib import Path
import sys,json,runpy
import hou
import numpy as np
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'BakedWardrobe/SideFX/PatternShowcase'))
import coupled

cfg=json.loads(Path('../../case.json').read_text())
meta=dict(np.load('../../meta.npz'))


def limit_band(cons,offset):
    # Additional tensile-only edges. The original fabric stays active in compression.
    if not cons.findPrimAttrib('compressstiffness'):
        cons.addAttrib(hou.attribType.Prim,'compressstiffness',-1.)
    group=cons.findPrimGroup('drape_edges')
    edges=group.prims()
    template=edges[0]
    attrs={a.name():template.attribValue(a) for a in cons.primAttribs()}
    pts=cons.points()
    opened=np.load('../../W49.npz')['start']
    extra=[]
    for ring,rest,cap in [(meta['top'],np.full(len(meta['top']),float(meta['flat'])/len(meta['top'])),1.08),
                          (meta['bottom'],np.full(len(meta['bottom']),float(meta['flat'])/len(meta['bottom'])),1.08),
                          *((r,meta['delta'],1.02) for r in meta['rings'])]:
        for i,j,d in zip(ring,np.roll(ring,-1),rest):
            target=float(d*.001*cap)
            start=float(np.linalg.norm(opened[i]-opened[j]))
            p=cons.createPolygon(is_closed=False)
            p.addVertex(pts[offset+int(i)])
            p.addVertex(pts[offset+int(j)])
            for key,val in dict(attrs,restlength=start,trp_open=start,trp_flat=target,
                                restlengthorig=target,stiffness=2.e8,compressstiffness=0.).items():
                p.setAttribValue(key,val)
            group.add(p)
            extra.append(target)
    print('added tensile edges',len(extra),attrs.get('compressstiffness'),flush=True)
    return extra


def limit_body(cons,ids):
    # Use the animated targets of existing soft body pins. This bounds the
    # whole displacement vector, including tangential motion, not just pressure.
    depth=np.load('../../../depth_B.npz')
    selected=depth['active'][ids]
    distances=depth['limit'][ids]*.001
    if not cons.findPrimAttrib('compressstiffness'):
        cons.addAttrib(hou.attribType.Prim,'compressstiffness',-1.)
    pins=[p for p in cons.prims() if p.attribValue('type')=='pin']
    groups=[g for g in cons.primGroups() if g.name()!='decay_pins']
    attrs=cons.primAttribs()
    result=cons.createPrimGroup('v09_support')
    keep=[]
    for pin in pins:
        point=pin.points()[0]
        i=point.number()
        if i>=len(ids) or not selected[i]:
            continue
        extra=cons.createPolygon(is_closed=False)
        extra.addVertex(point)
        for a in attrs:
            extra.setAttribValue(a,pin.attribValue(a))
        for key,v in dict(stiffness=2.e8,compressstiffness=0.,dampingratio=0.,
                          restlength=float(distances[i]),restlengthorig=float(distances[i])).items():
            extra.setAttribValue(key,v)
        for group in groups:
            if group.contains(pin):
                group.add(extra)
        result.add(extra)
        keep.append(i)
    assert len(keep)==selected.sum(),(len(keep),selected.sum())
    np.save('supported.npy',ids[keep])
    print('skin limits',len(keep),[g.name() for g in groups],flush=True)


class Trial(coupled.Coupled):
    def animate(self,*args):
        parts,target,locked=super().animate(*args)
        if cfg['limit'] in ('length','both'):
            extra=limit_band(hou.session.joint,self.n)
            self.lengths=np.r_[self.lengths,extra]
        if cfg['limit'] in ('depth','both'):
            limit_body(hou.session.joint,self.ids)
        parts[1]=(coupled.code('limited_waist','g.merge(hou.session.joint)'),0)
        return parts,target,locked


coupled.Coupled=Trial
runpy.run_path(str(here.parent/'BeltRetention/simulate_belt.py'))
