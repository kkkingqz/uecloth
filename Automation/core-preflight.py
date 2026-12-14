"""Classify only the two specified horizontal rows. No dynamic fit verdict."""
import csv
from collections import Counter
from pathlib import Path
import sys
import numpy as np
from torso_section import circumference_section

grid,study=map(Path,sys.argv[1:])
lengths={}
for body in 'ABCDE':
    src=study/f'Core-{body}-100-sport'
    base=np.load(Path((src/'input.txt').read_text().strip())/'base.npz')
    core=np.fromfile(src/'core.raw','<f4',3*13348).reshape(-1,3)
    skin=np.fromfile(src/'whole.bin','<f4',4*13348,offset=8).reshape(-1,4)
    tri=np.fromfile(src/'whole.bin','<i4',3*26692,offset=8+16*13348).reshape(-1,3)
    heights=[float(base['bust_z']-base['waist_z']),0.]
    def measure(x):
        return np.array([circumference_section(x[:,[1,0,2]].astype(float),tri,z) for z in heights])
    lengths[body]=measure(core),measure(skin)
    print(body,'inner, outer cm',np.round(lengths[body],2).tolist())
counts=Counter()
with (study/'preflight.csv').open('w') as stream:
    writer=csv.writer(stream)
    writer.writerow(['body','cut','fabric','outer_fit','inner_chest_cm','inner_waist_cm','max_chest_cm',
                     'max_waist_cm','inner_short','result'])
    for row in csv.DictReader((grid/'preflight.csv').open()):
        body=row['body']
        inner,outer=lengths[body]
        maximum=np.array([float(row['max_'+level+'_cm']) for level in ('chest','waist')])
        np.testing.assert_allclose(outer,[float(row['chest_cm']),float(row['waist_cm'])])
        short=[level for level,flag in zip(['chest','waist'],maximum<inner) if flag]
        status=row['status']
        result='ready' if status=='ready' else 'short_at_core' if short else 'short_at_skin' if status=='too_small' else status
        if status=='ready': assert not short
        writer.writerow([body,row['cut'],row['fabric'],status,*inner,*maximum,'+'.join(short),result])
        counts[row['fabric'],result]+=1
assert sum(counts.values())==80
print(counts)
