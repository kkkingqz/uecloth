from common import *
out=fresh('Teagan_A_D_F_peak_regions')
print(out,flush=True)
blender(out,'locate',here/'locate.py',*sys.argv[1:],out)
