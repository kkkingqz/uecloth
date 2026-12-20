"""Matched displacement boundary; only Vellum determines the unprescribed motion."""
import sys
import os
from pathlib import Path
import hou
import numpy as np

sf=Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX'
sys.path[:0]=[str(sf/'StandingGravity'),str(sf/'DenseMaterial')]
from experiment import run, geometry, code
from studio_preset import material, read_preset


class Press:
    steps=78
    pin_damping=.01

    def __init__(self,folder,zone):
        material(self,read_preset(os.environ['SF7_PRESET']))
        self.folder=folder
        self.zone=zone

    def skin(self,rig):
        v=rig['vertices_cm'].astype(float)
        with np.load(self.folder/'basis.npz') as basis:
            v[basis['ids']]+=basis['stand']*.1
        # Use the same mobile shell as SF7, then lock only the prescribed patch.
        m=rig['mobility']
        self.ids=np.unique(rig['faces'][(m[rig['faces']]>0).any(1)])
        with np.load(self.folder/(self.zone+'.npz')) as patch:
            self.press=np.zeros(len(v),'f')
            self.press[patch['ids']]=patch['vectors'][:,0,1]
        self.press=self.press[self.ids]
        if sys.argv[2:]==["center"]:
            self.press[abs(self.press)<.95]=0
        assert np.max(abs(self.press))==1
        return dict(vertices_cm=v,faces=rig['faces'],mobility=m)

    def partition(self,x,t,m):
        m[np.flatnonzero(self.press)]=0
        return x,t,m

    def colliders(self):
        with np.load(self.folder/'Reserve.npz') as shell:
            v=shell['v'][:,[0,2,1]]*[.001,.001,-.001]
            hou.session.reserve32=geometry(v,shell['f'],np.zeros(len(v),bool))
        return code('reserve32','g.merge(hou.session.reserve32)')

    def animate(self,inputs,settings,ids,t,x,fixed):
        np.testing.assert_array_equal(self.ids,ids)
        # The rest shell already includes gravity sag. No second gravity load.
        settings.update(gravityy=0.,veldamping=0.,collisionsiter=2,postcollisioniter=0)
        seq=np.repeat(x[None],self.steps+1,axis=0)
        u=np.interp(np.arange(len(seq)),[0,6,24,48,66,78],[0,0,1,1,0,0])
        seq[:,:len(ids),2]-=.015*(u*u*(3-2*u))[:,None]*self.press
        def frame():
            k=np.clip(hou.frame()-1,0,self.steps)
            j=int(k)
            return (seq[j]+(seq[min(j+1,self.steps)]-seq[j])*np.float32(k-j)).tobytes()
        hou.session.drive32=frame
        op=code('press32',"g.setPointFloatAttribValuesFromString('P',hou.session.drive32())",[inputs[0]])
        np.save('press.npy',self.press)
        return [(op,0),inputs[1]],seq,fixed


run('strong_dense',Press(Path.cwd().parent,sys.argv[1]))
