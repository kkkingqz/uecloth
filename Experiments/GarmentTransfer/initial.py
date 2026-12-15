from common import *
out=fresh('Anny_D_F_initial_envelope')
print(out,flush=True)
blender(out,'placement',here/'placement.py',sys.argv[1],out)
