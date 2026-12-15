"""Where the cap is exceeded on the way out of Chaos, before postprocessing."""
from pathlib import Path
from shirt_zones import regions
import csv,sys
import numpy as np

root=Path(sys.argv[1]).resolve()
prev=Path((root/'previous.txt').read_text().strip())
ready={r['case'] for r in csv.DictReader((root/'loaded.csv').open())}
def cases():
    for folder,groups in [(prev,['Hold','Elbow']),(root,[p.name for p in root.iterdir() if p.is_dir() and p.name.startswith(('Shoulder','Flex'))])]:
        for group in sorted(groups):
            for path in sorted((folder/group).glob('*.path')):
                if folder==prev and path.stem not in ['A','C']:continue
                base=Path(path.read_text().strip())
                name=(base/'inputs.txt').read_text().split()[0]
                if folder==prev or name in ready:yield base/name

out=[]
for p in cases():
    e,zones=regions(p)
    x=np.memmap(p/'before-limit.raw','<f4','r').reshape(-1,18608,3)[:,13348:]
    for t in sorted({60,min(len(x)-1,90),len(x)-1}):
        length=np.linalg.norm(x[t,e['a']]-x[t,e['b']],axis=1)
        ratio=length/e['cap']
        for name,which in zones.items():
            out.append(dict(case=p.name,step=t,zone=name,edges=int(which.sum()),
                            over=int((ratio[which]>1.000001).sum()),peak=round(float(ratio[which].max()),5),
                            excess_mm=round(float(np.maximum(length[which]-e['cap'][which],0).sum()*10),3)))
with (root/'strain.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(out[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(out)
