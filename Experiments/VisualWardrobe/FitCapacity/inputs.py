"""V04.4. Distances in mm, material ratios relative to the unchanged L pattern."""
import sys
import json
from pathlib import Path
import numpy as np
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'FitMeasures'))
from measures import item, CODES, norm, save, sew_paths, contour_lengths
from fit_inputs import strain, limits
from transfer import Geometry, Binding
from anchors import anchored

project=here.parents[2]
root=project/'Artifacts/VisualWardrobe'
matrix=project/'Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments'
patterns=root/'2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary'
previous=root/'2026-12-20_15-44-47Z_V04_3_L_Critical_Measures_and_Sparse_States'
profiles=root/'2026-12-20_14-20-23Z_V03_4_Anny_Travelling_Pressure_and_Slip/primary'
reserve=root/'2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve'
basis=root/'2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis'
# Explicit study hypotheses. Values have no authority as textile specifications.
MAXIMUM={'sport':(2.05,2.40,2.20),'rib':(1.50,2.25,1.80),
         'linen':(1.06,1.09,1.16),'denim':(1.08,1.10,1.15)}


def load(code,b,*,placement_only=False,prepared=None):
    g,info=item(patterns,code)
    spec={k:dict(zip(('warp','weft','bias'),v)) for k,v in MAXIMUM.items()}
    assert info['size']=='L' and info['hard_max_ratio'] is None
    cap=limits(g,dict(info,hard_max_ratio=spec))
    assert (cap>=g['work_ratio']).all()
    bodies = matrix if prepared is None else prepared
    primary = previous/'primary' if prepared is None else prepared/b
    with np.load(bodies/b/'rig.npz') as rig:
        fields=('vertices_cm','faces','waist_z') if placement_only else rig.files
        r={k:rig[k] for k in fields}
    x=np.ascontiguousarray(r['vertices_cm'],float)*10
    support=np.unique(np.concatenate([v for k,v in info['supports'].items() if k!='underband']))
    geo=Geometry(previous/'geometry.so',r['faces'],g)
    if (code,b)==('W49','B'):
        # Treat the fallen pair only as an external control. Place from T.
        with np.load(previous/'states/W49_T.npz') as donor:
            y=donor['cloth']
            cage=Binding(geo,donor['skin'],y).apply(x)['cage']
        y=geo.correct(x,anchored(g,y,cage,support)['loose'],g['work_ratio'])
    else:
        y=np.load(primary/f'{code}_{b}_shape2_loose.npz')['xyz_mm']
    return g,info,r,x,support,geo,cap,y


def expand(g,support,y,cap):
    center=y[support].mean(axis=0)
    scale=max(1.,float(np.min(cap/strain(g,y)))*(1-1e-6))
    return center+scale*(y-center),scale
