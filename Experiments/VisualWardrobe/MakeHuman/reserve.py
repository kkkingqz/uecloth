"""Повторная привязка замкнутых оболочек V01.3 на неизменной геометрии."""
import os
from pathlib import Path
import shutil
import sys
import numpy as np

sf = Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX'
sys.path.insert(0,str(sf/'AdaptiveCore'))
from model import compression, profile, read
from validate import bind

original, calibration = map(Path, sys.argv[1:])
ref=read('S')
old=np.load(calibration/'rig.npz')
np.testing.assert_array_equal(ref['vertices_cm'],old['vertices_cm'])
# Поле подвижности в материальных координатах контрольной S.
base=Path(os.environ['SF70'])
base.mkdir(exist_ok=True)
np.savez_compressed(base/'rig.npz',**ref,mobility=old['mobility'])
for b in 'SBT':
    folder=Path(b)
    folder.mkdir(exist_ok=True)
    for name in ('Collider','Minimum','Unfiltered'):
        shutil.copyfile(original/b/(name+'.npz'),folder/(name+'.npz'))
    model=read(b)
    maps=compression(model,profile())
    # Лицевые ветки MakeHuman наследуют жёсткую маску головы в UV Anny.
    prior=np.load(original/b/'maps.npz')
    maps['exclude']=np.maximum(maps['exclude'],prior['exclude'])
    np.savez_compressed(folder/'maps.npz',**maps)
    bind(b,True)
