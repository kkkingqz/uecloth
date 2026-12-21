"""V09.6.5. Prescribed displacements in mm, applied only at kinematic W21 vertices."""
import numpy as np

def mask(g,v,mode):
    if mode in ('standard','guard','confirm'):
        return v['pin'],v['blend']
    assert mode=='narrow'
    pin=g['support_distance_mm']<=25.
    assert pin.sum()==32 and v['pin'][pin].all()
    return pin,(~pin).astype('f')

class Pull:
    def __init__(self,p,uid,key,mode):
        assert key in ('rest','pull','relay','joined')
        g,v=p.open(uid)[1][-1]
        pin,_=mask(g,v,mode)
        left=v['loaded'][:,0]>0
        strap=(g['support_distance_mm']<=25)&left
        self.guard=mode in ('guard','confirm')
        if self.guard:
            assert key=='joined'
        self.static=key!='joined'
        self.lift=np.zeros(len(pin))
        if key=='pull':
            # Spread the displacement inside the held region, end before the dynamic edge.
            u=np.clip((220-g['support_distance_mm'])/195,0,1)
            self.lift=20.*pin*np.clip(v["loaded"][:,0]/80.,0.,1.)*u*u*(3-2*u)
        if key=='relay':
            assert mode=='standard'
            # Deliberately move the lower support boundary as a positive control.
            self.lift=20.*pin*np.clip(v['loaded'][:,0]/80.,0.,1.)
        if key in ('pull','relay'):
            assert np.allclose(self.lift[strap],20.)
        self.loaded=self.lift.any()

    def constrain(self,c,y):
        from types import SimpleNamespace
        from StrapTransfer.guard import Ceiling
        m=c.models[-1]
        if not hasattr(self,'project'):
            geo=SimpleNamespace(t=c.geo.t,f=c.geo.f,g=dict(m.g,work_ratio=m.envelope))
            self.project=Ceiling(geo,c.bound,y)
        self.gpu=0.
        for _ in range(3):
            y,ms=self.project.apply(c.bound,y)
            self.gpu+=ms
        return y

    def step(self,c,guide,tick):
        if self.guard and tick:
            result=guide.copy()
            result[:c.n]=self.constrain(c,guide[:c.n])
            c.current=result[:c.n]
            return result
        if not self.loaded:
            return guide
        frame=tick-36
        u=np.clip(min((frame-30)/30,(120-frame)/30),0.,1.)
        result=guide.copy()
        result[:c.n,2]+=u*self.lift
        c.current=result[:c.n]
        return result
