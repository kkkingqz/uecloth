"""Use the only new start that passed the original tests on cloth and skin."""
import sys, csv
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'GarmentRelease'))
from prepare import fixture,sha
from analyze import load,skin,norm

d,static,pre,fix=map(Path,sys.argv[1:])
case='teagan30_L'
valid=[r for r in csv.DictReader((static/'static.csv').open()) if int(r['ok'])]
assert len(valid)==3 and all(r['case']==case and r['level']=='1' for r in valid)
assert len({r['sha256'] for r in valid})==1
stem=case+'_1_1'
x=np.load(static/(stem+'.npy'))
pos=d/'compressed.npz'
np.savez(pos,welded_m=(x*.01).astype('f'))
ref=fix/'teagan30.npz'
row=next(r for r in csv.DictReader((fix/'inputs.csv').open()) if r['garment']+r['size']+'_'+r['id']==case)
row.update(case=case,mode='compressed',fixed_file=ref,fixed_sha256=sha(ref),position_file=pos,file_sha256=sha(pos))
key=fixture(d,row)
g=load(d,key,row)
target=np.load(pre/(stem+'.npz'))['skin']
z=norm(target-g['body']).astype('f')
assert np.max(z-g['caps'][0])<1e-5
err=norm(skin(g,z)-target).max()
print('Surface error, cm',err)
assert err<.0001
z.tofile(d/(key+'.depth'))
with (d/'selected.csv').open('w') as f:
    writer=csv.DictWriter(f,row.keys(),lineterminator='\n')
    writer.writeheader()
    writer.writerow(row)
with (d/'cases.txt').open('w') as f:
    for variant in ['equal','four','eight','cross8']:
        for i in [1,2,3]:print(f'{key}|1|{key}_{variant}_{i}|{variant}',file=f)
