"""Shared P0 pose parameterization and P1 reference. World cm, row vectors."""
from pathlib import Path
import sys
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent/'Tee'))
from common import Metric, norm, read_body, skinner, table
from motions import rotation, X, Y


class Model:
    def __init__(self, p, run, k):
        self.k = k
        self.folder = p/k
        self.top, raw = read_body(self.folder)
        self.tri = self.top['faces'].astype('i')
        self.labels = list(self.top['labels'])
        self.heads = raw['bone_heads_cm'].astype(float)
        self.g = Metric(p)
        fixed = np.load(run/'soft'/k/'stand_fixed.npz')
        self.rest, self.shirt = fixed['skin'], fixed['shirt']
        self.skin = skinner(self.top, self.rest)
        ref = np.load(run/'local42'/k/'binding.npz')
        self.ids, self.w, self.delta = ref['ids'],ref['w'],ref['delta'][1]
        self.bent = np.load(run/'soft'/k/'bend_fixed.npz')['shirt']
        self.weights = self.w[:,:,None]
        self.center = (self.weights*self.rest[self.ids]).sum(1)
        self.left = ((self.rest[self.ids]-self.center[:,None])*self.weights).transpose(0,2,1)
        # Bands are fixed in material coordinates, using the A cutting form.
        g = self.g
        x, _, z = g.form.T
        rim = np.unique(g.rim)
        self.hem = rim[z[rim]<20]
        self.cuffs = rim[(abs(x[rim])>15)&(z[rim]>30)]
        self.side = np.where((abs(x)>12)&(z>20)&(z<34))[0]
        self.arm = np.clip((abs(x)-14)/7,0,1)*np.clip((z-33)/6,0,1)
        self.arm[self.cuffs] = 1
        assert (len(self.hem),len(self.cuffs)) == (64,55)
        for clip, b, l in (('bend',38,0),('arms_up',0,113),('bend_arms',24,78)):
            np.testing.assert_allclose(self.pose(b,l),np.load(self.folder/(clip+'.npz'))['transform_cm'][90],atol=1e-8)

    def pose(self, bend, lift):
        m = np.tile(np.eye(4),(len(self.labels),1,1))
        for i,(name,parent) in enumerate(zip(self.labels,self.top['parents'])):
            if parent<0:
                continue
            m[i] = m[parent]
            if name.startswith('spine'):
                axis, angle = X,bend/5
            elif name.startswith(('clavicle.', 'upperarm01.')):
                angle = lift*(.24 if name.startswith('clavicle') else .76)
                axis, angle = Y, -angle if name.endswith('.L') else angle
            else:
                continue
            m[i] = m[i] @ rotation(axis,np.array([angle]),self.heads[i])[0]
        return m[:,:3]

    def joints(self, pose):
        pts = np.einsum('nij,nj->ni',pose,np.column_stack([self.heads,np.ones(len(self.heads))]))
        return dict(zip(self.labels,pts))

    def patch(self, skin):
        pts = skin[self.ids]
        center = (self.weights*pts).sum(1)
        u,_,vh = np.linalg.svd(self.left @ (pts-center[:,None]))
        u[:,:,-1] *= np.sign(np.linalg.det(u@vh))[:,None]
        rot = u@vh
        return center+rotate(self.shirt-self.center,rot),rot

    def directions(self, pose):
        j = self.joints(pose)
        side = np.sign(self.g.form[:,0])
        axis = np.zeros_like(self.shirt)
        for name,sel in (('L',side>=0),('R',side<0)):
            d = j['upperarm01.'+name]-j['lowerarm01.'+name]
            axis[sel] = d/norm(d)
        return axis,pose[self.labels.index('spine03'),:,2]

    def shifts(self, pose, skin, shirt):
        # Relative to the same material points transported by P1 patches without keys.
        displacement = (shirt-self.patch(skin)[0])*10
        axis,up = self.directions(pose)
        return (float(np.median((displacement*axis).sum(1)[self.cuffs])),
                float(np.median(displacement[self.side]@up)),float(np.median(displacement[self.hem]@up)))


def rotate(x,r):
    return np.einsum('ni,nij->nj',x,r)
