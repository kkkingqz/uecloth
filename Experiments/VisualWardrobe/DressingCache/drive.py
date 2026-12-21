"""V08 drive on cached maps. One instance per character and component, not per clip."""
import numpy as np
from model import Model
from package_io import MAPS, mapping

class Equipped(Model):
    def __init__(self,package,uid,code):
        body,layers,fit=package.open(uid)
        self.key=code+'_'+package.body
        self.b=package.body
        self.g,a=layers[uid.split('_').index(code)]
        reserve={k[6:]:v for k,v in body.items() if k.startswith('guard_')}
        self.attach_geometry(body,reserve)
        self.rest=body['stand_mm']
        self.guide=a['unloaded']
        self.ids=a['load_ids']
        self.w=a['load']
        self.depth=a['room_mm']
        self.press=a['inward_mm']
        self.weights=self.w/self.w.sum()
        self.active=self.w>0
        self.core=self.w>.5
        self.faces=self.f[np.isin(self.f,self.ids).any(1)]
        self.held=a['held']
        self.held_tri=self.held[self.g['f']].all(1)
        self.boundary=self.held[self.g['f']].any(1)&~self.held_tri
        self.rim=a['delta_mm'].copy()
        self.rim[self.active]=0
        self.warp=self.g['work_ratio']
        self.envelope=self.g['hard_ratio']
        self.offset_mm=fit[code+'_offset_mm']
        self.pin=a['pin']
        self.blend=a['blend']
        self.p=dict(skin_mm=self.rest.copy(),return_xyz_mm=a['loaded'],delta_mm=a['delta_mm'])
        self.p['skin_mm'][self.ids]+=a['delta_mm']
        self.n=dict(skin_mm=self.rest,return_xyz_mm=self.guide,return_held=self.held)
        for k in MAPS:
            setattr(self,k,mapping(a,k))
        for k in ('fade','rel','ax','t0','dist'):
            setattr(self,k,a[k])
        self.hold=self.prev=0.

    def step(self,pose,base_mm,skin_mm,inertia_mm,gain=1.):
        # Explicit inputs avoid the historical clip's scripted pressure release.
        return self.drive(pose,skin_mm,inertia_mm,base_mm=base_mm,gain=gain)
