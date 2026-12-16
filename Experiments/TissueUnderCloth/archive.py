"""Prepare a local review ZIP and verify extracted bytes."""
from records import *
import shutil,zipfile,json,base64
c,b,tables,root=map(Path,sys.argv[1:])
build='TRP_8.6_'+root.name.split('_Anny')[0]
d=root/'review'
license,=Path('.venv-anny/lib').glob('python*/site-packages/anny-*.dist-info/licenses/LICENSE')
shutil.copy(license,d/'Anny-LICENSE')
(d/'README.txt').write_text(Path(__file__).with_name('review.txt').read_text().replace('__BUILD__',build))
for f in ['index.html','player.js','view.js']:
    assert (d/f).read_bytes()==Path(__file__).with_name(f).read_bytes()
for p in tables.rglob('*'):
    if p.suffix in ['.csv','.svg']:
        target=d/'tables'/p.relative_to(tables)
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copy(p,target)
count=0
for k in 'ABHNLOT':
    obj=json.loads((d/'data'/(k+'.js')).read_text().split(',',1)[1].strip()[:-1])
    f=obj['frames']
    count+=len(f)
    for mode in ['32','34','band']:
        folder,label=(b,f'teagan32_{k}_sliding_1') if mode=='band' else (c,f'teagan{mode}_{k}_moving_1')
        _,x,z,p,q,y=buffers(folder,label)
        values=obj['options'][mode]
        assert base64.b64decode(values['x'])==y[f].tobytes()
        assert base64.b64decode(values['z'])==z[f].tobytes()
        if x is not None:assert base64.b64decode(values['cloth'])==x[f].tobytes()
    s=baseline(c,k)
    free=s['pose'][f].copy()
    free[:,s['active']]+=s['full'][f]
    assert base64.b64decode(obj['options']['free']['x'])==free.tobytes()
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
