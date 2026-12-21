"""Apply existing V08.6 geometric limits and hit correction to W21."""
import numpy as np
from refine import Project,wp,k

class Ceiling(Project):
    def __init__(self,geo,x,y):
        self.tris=wp.array(np.arange(len(geo.t)),dtype=wp.int32)
        self.vertices=wp.array(np.arange(len(y)),dtype=wp.int32)
        self.pre=wp.empty(len(y),dtype=wp.vec3)
        super().__init__(geo,x,y)

    def launch(self):
        self.mesh.refit()
        for j in range(12):
            for offset,count in self.blocks[::(-1 if j%2 else 1)]:
                wp.launch(k.limits,count,inputs=[self.p,self.faces,self.order,self.basis,offset,j%2,.985])
        wp.copy(self.pre,self.p)
        self.lift.zero_()
        wp.launch(k.hit_lift,len(self.faces),inputs=[self.mesh.id,self.p,self.faces,self.tris,self.lift])
        wp.launch(k.hit_touch,self.n,inputs=[self.p,self.vertices,*self.vf,self.lift])
        wp.copy(self.r,self.p)
