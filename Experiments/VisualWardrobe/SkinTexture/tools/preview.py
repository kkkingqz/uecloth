import sys, os, numpy as np, glb, render
KIT = os.environ.get('KIT', 'TRP-Body-UV-v1')
from PIL import Image
prefix = sys.argv[1]; out = sys.argv[2]; fig = sys.argv[3] if len(sys.argv)>3 else 'S'
mesh = glb.load(f'{KIT}/Meshes/Anny_{fig}.glb')
tex = render.load_tex(prefix)
views = {
 'front': dict(eye=(0,0.0,4.2), target=(0,-0.04,0.05), fov=24, W=700, H=1100),
 'back':  dict(eye=(0,0.0,-4.0), target=(0,-0.04,0.05), fov=24, W=700, H=1100),
 'face':  dict(eye=(0.12,0.63,0.62), target=(0,0.615,0.08), fov=24, W=800, H=900),
 'face0': dict(eye=(0.0,0.62,0.60), target=(0,0.615,0.08), fov=22, W=800, H=900),
 'torso': dict(eye=(0.35,0.35,1.5), target=(0,0.25,0.06), fov=24, W=800, H=900),
 'hand':  dict(eye=(0.75,0.25,0.75), target=(0.44,0.07,0.24), fov=24, W=800, H=800),
 'feet':  dict(eye=(0.25,-0.45,0.95), target=(0.0,-0.77,0.08), fov=26, W=900, H=700),
}
sel = sys.argv[4].split(',') if len(sys.argv)>4 else list(views)
for k in sel:
    im = render.render(mesh, tex, **views[k]); im.save(f'{out}_{k}.png'); print(k)
