"""60 Hz hand-off from V02 to V08, in Anny axes. No motion names or garment lookups."""
from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

from stream import unpack
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ContactMotion'))
from layers import Data


@dataclass(frozen=True)
class Pose:
    step: int
    reset: bool
    support_lr: np.ndarray
    matrix_cm: np.ndarray
    joint_mm: np.ndarray
    velocity_mm_s: np.ndarray
    omega_rad_s: np.ndarray
    acceleration_mm_s2: np.ndarray


def motion(pack,body):
    """Replay the very same route as FSequence. Ignore identities after resolution."""
    _,_,clips=unpack(pack,body)
    keys=(pack/'clips.txt').read_text().splitlines()
    if not keys or len(keys)!=len(clips):
        raise ValueError('ambiguous clip identifiers')
    with np.load(pack/(body+'.rig.npz')) as bind:
        if int(bind['rate'])!=60 or bind['heads_cm'].shape!=(clips[keys[0]].shape[1],3):
            raise ValueError('incompatible rig')
        rig=bind['heads_cm']
    with np.load(pack/'support.npz') as source:
        contacts=dict(source)
    step=0
    route=(pack/'route.txt').read_text().splitlines()
    if not route:
        raise ValueError('empty route')
    for line in route:
        action,key=line.split()
        if key not in clips or action not in ('reset','continue') or (not step and action!='reset'):
            raise ValueError(line)
        if contacts[key].shape!=(len(clips[key]),2):
            raise ValueError('support timeline')
        for i,m in enumerate(clips[key]):
            reset=action=='reset' and i==0
            r=m[:,:,:3].astype(float)
            pos=((r@rig[:,:,None])[...,0]+m[:,:,3])*10
            if reset:
                vel=np.zeros_like(pos)
                omega=np.zeros_like(pos)
                acc=np.zeros_like(pos)
            else:
                vel=(pos-last_pos)*60
                omega=Rotation.from_matrix(r@last_r.swapaxes(1,2)).as_rotvec()*60
                acc=(vel-last_v)*60
            yield Pose(step,reset,contacts[key][i],m,pos,vel,omega,acc)
            last_pos,last_v,last_r=pos,vel,r
            step+=1


class Layers:
    """Diagnostic readback only. V03.5 decoding adds the gravity field exactly once."""
    read=Data.read
    layers=Data.layers

    def __init__(self,pack,body,folder):
        self.body=body
        self.folder=folder
        _,self.ids,clips=unpack(pack,body)
        self.joints=next(iter(clips.values())).shape[1]
        self.data=self.read('stream')

    def at(self,pose):
        shot=self.data[pose.step]
        if not np.array_equal(pose.matrix_cm,shot['m']):
            raise ValueError('pose and surface are out of sync')
        return self.layers(shot)
