"""Local review only. Compare decoded samples to the editor records and verify the ZIP."""
from observe import *
from PIL import Image
import shutil,zipfile,json,base64
main,external,pinned,tables,root=map(Path,sys.argv[1:])
build='TRP_9_'+root.name.split('_Skirts')[0]
d=root/'review'
license,=Path('.venv-anny/lib').glob('python*/site-packages/anny-*.dist-info/licenses/LICENSE')
shutil.copy(license,d/'Anny-LICENSE')
src=Path(__file__).parent
(d/'README.txt').write_text((src/'review.txt').read_text().replace('__BUILD__',build))
for f in ['index.html','player.js']:
    assert (d/f).read_bytes()==(src/f).read_bytes()
for p in tables.rglob('*.csv'):
    target=d/'tables'/p.relative_to(tables)
    target.parent.mkdir(exist_ok=True,parents=True)
    shutil.copy(p,target)
assert (d/'panel.html').read_text().count('<td>')==480
shots=d/'angles'
shots.mkdir(exist_ok=True)
for target in ('full','waist','hips','hem','side','wide'):
    for side in 'AB':
        name=target+side
        Image.frombytes('RGBA',(540,540),(root/(name+'.rgba')).read_bytes()).save(shots/(name+'.png'))
count=0
for folder,prefix in ((main,''),(external,'post_'),(pinned,'belt_'),(pinned,'play_')):
    for r in jobs7(folder):
        if r['rep']!='1':continue
        if prefix in ('post_','play_') and not r['key'].endswith('_A'):continue
        key=prefix+r['key']
        obj=json.loads((d/'data'/(key+'.js')).read_text().split(',',1)[1].strip()[:-1])
        raw,x,z,p,q,y=read7(folder,r)
        frames=np.array(obj['frames'])
        count+=len(frames)
        for name,a in [('x',y),('z',z),('cloth',x)]:
            assert base64.b64decode(obj['options']['fit'][name])==a[frames].tobytes()
assert count==29*18+2*321 and len(list((d/'data').glob('*.js')))==31
assert len(list((d/'patterns').glob('*.obj')))==2
assert len(list((d/'patterns').glob('*.svg')))==6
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
