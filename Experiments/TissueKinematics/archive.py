"""Local handoff only. Keep the large editor buffers in the run directories."""
import hashlib,sys,shutil,zipfile
from pathlib import Path

src,tables,root=map(Path,sys.argv[1:])
build='TRP_8.5_'+root.name.split('_Anny')[0]
d=root/'review'
license,=Path('.venv-anny/lib').glob('python*/site-packages/anny-*.dist-info/licenses/LICENSE')
shutil.copy(license,d/'Anny-LICENSE')
(d/'README.txt').write_text(Path(__file__).with_name('review.txt').read_text().replace('__BUILD__',build))
for p in tables.rglob('*'):
    if p.suffix in ['.csv','.json','.svg']:
        target=d/'tables'/p.relative_to(tables)
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copy(p,target)
(d/'tracks').mkdir(exist_ok=True)
for key in 'ABHNLOT':
    shutil.copy(src/(key+'_tracks.npz'),d/'tracks')
paths=sorted(p for p in d.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=d/'SHA256SUMS'
manifest.write_text(''.join(f'{sha(p)}  {p.relative_to(d)}\n' for p in paths))
archive=root/(build+'.zip')
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for p in paths+[manifest]:
        z.write(p,p.relative_to(root))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in paths+[manifest]:
        assert z.read(p.relative_to(root).as_posix())==p.read_bytes()
archive.with_suffix('.zip.sha256').write_text(f'{sha(archive)}  {archive.name}\n')
print(archive,sha(archive),archive.stat().st_size)
