"""Check every re-imported face corner, add portable metadata and pack the handoffs."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from PIL import Image
from atlas import SIZE, write

here=Path(__file__).resolve().parent
root=Path(sys.argv[1])
licenses=Path(sys.argv[2])
prefix='TRP-'
results=[]
for archive in sorted((root/'source').glob('*.npz')):
    name=archive.stem
    with np.load(archive) as m:
        corners=m['xyz'][m['faces'].ravel()]
        uv=m['uv'][m['uv_faces'].ravel()]
        folder='Body' if name.startswith('Anny') else 'Garments'
        for ext in ('glb','obj'):
            file=name+'.'+ext
            back=np.load(root/'check'/(file+'.npy'))
            assert back.shape==(len(corners),5)
            pos_error=float(np.max(np.abs(corners-back[:,:3])))
            uv_error=float(np.max(np.abs(uv-back[:,3:])))
            assert max(pos_error,uv_error)<1.e-6, (file,pos_error,uv_error)
            results.append(dict(file=file,triangles=len(corners)//3,position_error_m=pos_error,uv_error=uv_error))
            if ext=='glb':
                with (root/folder/'Meshes'/file).open('rb') as stream:
                    stream.seek(12)
                    count,kind=struct.unpack('<I4s',stream.read(8))
                    assert kind==b'JSON'
                    gltf=json.loads(stream.read(count))
                primitive,=gltf['meshes'][0]['primitives']
                assert set(primitive['attributes'])=={'POSITION','NORMAL','TANGENT','TEXCOORD_0'}
                assert len(gltf['nodes'])==1 and 'images' not in gltf
                material=gltf['materials'][primitive['material']]['pbrMetallicRoughness']
                assert material.get('baseColorFactor',[1]*4)==[1]*4
                assert material['metallicFactor']==0
            else:
                mtl=(root/folder/'Meshes'/(name+'.mtl')).read_text()
                assert 'Kd 1.000000 1.000000 1.000000' in mtl
assert len(results)==36
with (root/'verification.csv').open('w') as stream:
    w=csv.DictWriter(stream,fieldnames=results[0],lineterminator='\n')
    w.writeheader()
    w.writerows(results)
for folder in (root/'Body/UV',*(root/'Garments/UV').iterdir()):
    legend=json.loads((folder/'Parts.json').read_text())
    with Image.open(folder/'Mask.png') as image:
        mask=np.asarray(image)
    with Image.open(folder/'Parts.png') as image:
        rgb=np.asarray(image)
    assert mask.shape==(SIZE,SIZE)
    assert np.array_equal(mask==255,rgb.any(axis=2))
    assert np.count_nonzero(mask)==sum(r['pixels'] for r in legend)
    for k in ('Outline','Wire'):
        with Image.open(folder/(k+'.png')) as image:
            assert image.size==(SIZE,SIZE)
            image.verify()

patterns=Path('Patterns/Womenswear')
shutil.copyfile(patterns/'fabrics.json',root/'Garments/fabrics.json')
layouts=json.loads((root/'Garments/layouts.json').read_text())
assert len(layouts)==53
for rec in layouts:
    code=rec['code']
    assert code not in ('W13','W40')
    draft=ET.parse(root/'Garments/Layouts'/(code+'_L.svg'))
    assert [e.attrib['id'] for e in draft.getroot()]==list(rec['parts'])
    source=json.loads((patterns/'garments'/(code+'.json')).read_text())
    record=source['sizes']['L']
    rec['seams']=record['seams']
    rec['finishes']=record['finishes']
    rec['closures']=record['closures']
    if not rec['captured']:
        continue
    with (root/'Garments/UV'/code/'corners.csv').open() as stream:
        rows=list(csv.DictReader(stream))
    mm=np.array([[float(r['x_mm']),float(r['y_mm'])] for r in rows])
    xy=mm*rec['px_per_mm']+np.array([rec['parts'][r['panel']]['origin_px'] for r in rows])
    tex=xy/[SIZE,-SIZE]+[0,1]
    for body in 'SBT':
        with np.load(root/'source'/f'{code}_L_Anny_{body}.npz') as m:
            np.testing.assert_array_equal([int(r['point']) for r in rows],m['faces'].ravel())
            np.testing.assert_allclose(tex,m['uv'][m['uv_faces'].ravel()],rtol=0,atol=1.e-7)
write(root/'Garments/layouts.json',layouts)
shutil.copyfile(licenses/'anny-0.6.2.dist-info/licenses/LICENSE',root/'Body/Anny-LICENSE.txt')
shutil.copyfile(licenses/'anny/data/mpfb2/LICENSE.md',root/'Body/MPFB2-CC0.md')
for label,suffix in [('Body','Body-UV-v1'),('Garments','Garments-L-UV-v1')]:
    base=root/label
    shutil.copyfile(here/(label+'.md'),base/'README.md')
    files=sorted(p for p in base.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
    hashes=base/'SHA256SUMS'
    hashes.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(base))+'\n' for p in files))
    archive=root/(prefix+suffix+'.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as out:
        for p in [*files,hashes]:
            entry=zipfile.ZipInfo(str(p.relative_to(base)),date_time=(2026,12,20,0,0,0))
            entry.external_attr=0o100644 << 16
            out.writestr(entry,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(archive) as check:
        assert check.testzip() is None
    print(archive.name, archive.stat().st_size, len(files)+1)
