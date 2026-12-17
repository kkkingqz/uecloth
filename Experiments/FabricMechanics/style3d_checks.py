"""Compare direct and captured CUDA steps, exercise reset and archive readback."""
import json
from pathlib import Path
import sys

import numpy as np

import cloth_exchange as ex
from style3d_suite import gpu, lookup, read_scenes, write_rows


def checks(suite,out):
    gpu.initialize()
    scenes = read_scenes(suite)
    materials = json.loads((out/'materials.json').read_text())
    controls = []
    for prefix in ('pull_+90_04','slide_+00_04','crush'):
        scene = lookup(scenes,prefix)
        record = ex.load(out/'runs'/('main__'+scene[0]['name']))[1]['position_m']
        model,_ = gpu.build(scene,materials)
        steps,_ = gpu.simulate(scene,model,frames=4,capture=False)
        direct = steps['position_m']
        diff = np.linalg.norm(direct-record[:len(direct)],axis=2).max()*1000
        print('direct replay',prefix,'mm',diff)
        ex.require(diff<.001,'direct vs graph mismatch in first four frames')
        controls.append(dict(control='graph',case=scene[0]['name'],states=len(direct),max_mm=diff))
    for left,right in [('stretch_2d','stretch_transfer'),
                       ('across_AA_16mN_15mm_s04','pull_+90_16mN_15mm_s04_+0.00_normal_cap10')]:
        x,y = [ex.load(out/'runs'/('main__'+n))[1]['position_m'] for n in (left,right)]
        diff = np.linalg.norm(x-y,axis=2).max()*1000
        controls.append(dict(control='paired',case=left,states=len(x),max_mm=diff))
    write_rows(out/'checks.csv',controls)


if __name__=='__main__':
    checks(*map(Path,sys.argv[1:]))
