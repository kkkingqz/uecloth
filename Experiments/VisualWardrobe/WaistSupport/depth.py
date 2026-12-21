"""Use V03 material IDs on the full path from waist to hips."""
from pathlib import Path
import sys
import numpy as np
from setup_case import repo,matrix
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'MovingContact'))
from slide import body_inputs

root=repo/'Artifacts/VisualWardrobe'
args=(root/'2026-12-20_14-20-23Z_V03_4_Anny_Travelling_Pressure_and_Slip/inspect.so',
      root/'2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia',
      root/'2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve',
      root/'2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis')


def prepare(out,b):
    x,f,ins,room,travel=body_inputs(b,*args)
    rig=np.load(matrix/b/'rig.npz')
    np.testing.assert_array_equal(f,rig['faces'])
    np.testing.assert_array_equal(rig['vertices_cm'],np.load(args[1]/b/'rig.npz')['vertices_cm'])
    z=rig['vertices_cm'][:,2]*10
    hip,waist=10*rig['hips_z'],10*rig['waist_z']
    active=(z>hip-65)&(z<waist+70)&(travel.g>.5)
    assert (room[active]>0).all()
    # V03.4 belt request bounded by the per-point map and clearance to Reserve.
    limit=np.minimum(room,15.)
    print(b,hip,waist,active.sum(),np.percentile(room[active],[0,10,50,90,100]))
    np.savez(out/f'depth_{b}.npz',active=active,limit=limit,room=room)


if __name__=='__main__':
    for b in 'BST':
        prepare(Path(sys.argv[1]),b)
