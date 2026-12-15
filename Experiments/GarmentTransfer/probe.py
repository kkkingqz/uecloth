from common import *
out=fresh('Teagan_A_D_F_contact_interiors')
print(out,flush=True)
blender(out,'surface',here/'surface.py',*sys.argv[1:],out,limit=600)
