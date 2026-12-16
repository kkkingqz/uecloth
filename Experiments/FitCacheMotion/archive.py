"""Prepare a local review ZIP and verify extracted bytes."""
from geo import *
from PIL import Image
import shutil,zipfile,json,base64
c,b,tables,root=map(Path,sys.argv[1:])
build='TRP_8.7_'+root.name.split('_Fit_cache')[0]
d=root/'review'
license,=Path('.venv-anny/lib').glob('python*/site-packages/anny-*.dist-info/licenses/LICENSE')
shutil.copy(license,d/'Anny-LICENSE')
(d/'README.txt').write_text(Path(__file__).with_name('review.txt').read_text().replace('__BUILD__',build))
for f in ['index.html','player.js']:
    assert (d/f).read_bytes()==Path(__file__).with_name(f).read_bytes()
for p in tables.rglob('*'):
    if p.suffix in ['.csv','.svg']:
        target=d/'tables'/p.relative_to(tables)
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copy(p,target)
assert (d/'panel.html').read_text().count('<td>')==320
shots=d/'angles'
shots.mkdir(exist_ok=True)
for target in ('full','wrist','elbow','armhole','neck','hem','bust'):
    for side in 'AB':
        name=target+side
        Image.frombytes('RGBA',(540,540),(root/(name+'.rgba')).read_bytes()).save(shots/(name+'.png'))
count=0
for folder in (c,b):
    for r in jobs7(folder):
        if r['rep']!='1' or r['key']=='same32_A':continue
        key=r['key']+('_rest' if r['source'] else '')
        obj=json.loads((d/'data'/(key+'.js')).read_text().split(',',1)[1].strip()[:-1])
        raw,x,z,p,q,y=read7(folder,r)
        frames=np.array(obj['frames'])-(1261-len(raw))
        count+=len(frames)
        for name,a in [('x',y),('z',z),('cloth',x)]:
            assert base64.b64decode(obj['options']['fit'][name])==a[frames].tobytes()
assert count==324 and len(list((d/'data').glob('*.js')))==18
paths=sorted(p for p in d.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
manifest=d/'SHA256SUMS'
manifest.write_text(''.join(f'{sha(p)}  {p.relative_to(d)}\n' for p in paths))
archive=root/(build+'.zip')
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for p in paths+[manifest]:z.write(p,p.relative_to(root))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in paths+[manifest]:assert z.read(p.relative_to(root).as_posix())==p.read_bytes()
archive.with_suffix('.zip.sha256').write_text(f'{sha(archive)}  {archive.name}\n')
print(count,archive,sha(archive),archive.stat().st_size)
