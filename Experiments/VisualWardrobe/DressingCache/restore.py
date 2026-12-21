"""Consumer requires only this file, package_io.py, NumPy and the static package."""
import sys
import csv
import time
import zlib
import json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from package_io import Package

def arrays(file,*data):
    with file.open('xb') as fp:
        for a in data:
            a=np.ascontiguousarray(a,'<i4' if a.dtype.kind in 'iu' else '<f4')
            if not np.isfinite(a).all():
                raise ValueError(file)
            np.int32(len(a)).tofile(fp)
            a.tofile(fp)

def reconstruct(package,uid):
    body,layers,fit=package.open(uid)
    skin=body['stand_mm'].copy()
    skin[fit['ids']]+=fit['delta_mm']
    xyz=[]
    for code,(_,piece) in zip(uid.split('_'),layers,strict=True):
        # Evaluate CSR in its original order without the offline SciPy dependency.
        ind=piece['bind_indptr']
        if not np.all(np.diff(ind)>0):
            raise ValueError('unbound cloth particle')
        samples=skin[piece['bind_indices']]*piece['bind_data'][:,None]
        xyz.append(np.add.reduceat(samples,ind[:-1],axis=0)+fit[code+'_offset_mm'])
    return skin,xyz

def export(package,uid,out):
    started=time.perf_counter()
    skin,coords=reconstruct(package,uid)
    elapsed=(time.perf_counter()-started)*1000
    b,layers,fit=package.open(uid)
    # In the UE probe, the moving exterior must come first in the particle array.
    pos=np.vstack(coords[::-1])
    pin=np.concatenate([v['pin'] for g,v in layers[::-1]])
    weight=np.concatenate([v['blend'] for g,v in layers[::-1]])
    faces,uv=[],[]
    offset=0
    for g,v in layers[::-1]:
        assert np.array_equal(g['labels'][g['face_uv']],g['f'])
        faces.append(g['f']+offset)
        uv.append(g['uv'][g['face_uv']])
        offset+=len(g['mass'])
    faces=np.vstack(faces)
    n=len(pos)
    assert offset==n and pin.shape==weight.shape==(n,)
    room=out/'room'/uid
    room.mkdir(parents=True)
    (room/'clips.txt').write_text(f'Anny {package.body}|{uid}|{uid}|L\nstand|stand|1|0|0\n')
    with (room/'sf7.bin').open('xb') as fp:
        np.array([0x31504653,1,60,1],'<i4').tofile(fp)
        for x,f in [(skin,b['faces']),(pos,faces)]:
            np.array([len(x),len(x),f.size],'<i4').tofile(fp)
            np.arange(len(x),dtype='<i4').tofile(fp)
            f.astype('<i4').tofile(fp)
            np.zeros((len(x),4),'<f4').tofile(fp)
        x,y=[np.ascontiguousarray(a*.001,'<f4') for a in (skin,pos)]
        x.tofile(fp)
        y.tofile(fp)
    if uid!='W09':
        g,v=layers[-1]
        coll,tri=v['collider'],v['collider_faces'].ravel()
        with (room/'support.bin').open('xb') as fp:
            np.array([0x314b5357,n,len(coll),len(tri)],'<i4').tofile(fp)
            pin.astype('u1').tofile(fp)
            weight.astype('<f4').tofile(fp)
            coll.astype('<i4').tofile(fp)
            tri.astype('<i4').tofile(fp)
        mat=json.loads(str(g['material']))
        (room/'fabric.txt').write_text('|'.join(map(str,[mat['density_g_m2']*.001,mat['bend'],
                       mat['warp'],mat['weft'],mat['bias']]))+'\n')
        folder=out/'main/input'/uid
        folder.mkdir(parents=True)
        ids=np.arange(n)
        links=np.repeat(ids[:,None],3,axis=1)
        factors=np.zeros((n,3),'f')
        factors[:,0]=1
        arrays(folder/'full.mesh',ids,faces.ravel(),np.vstack(uv).reshape(-1,2)*.1,links.ravel(),factors.ravel())
        arrays(folder/'all.body',coll,tri)
        if 'collider_mm' in fit:
            arrays(folder/'stance.body',coll,tri)
            arrays(folder/'stand.caps',fit['collider_mm']*.001)
    crc=lambda a:f'{zlib.crc32(a):08x}'
    return dict(uid=uid,skin_crc=crc(x),cloth_crc=crc(y),points=n,pinned=int(pin.sum()),
                free=int((~pin).sum()),read_ms=round(elapsed,4),key=package.index['keys'][uid])

def restore(folder,out):
    folder,out=folder.resolve(),out.resolve()
    # Enforce a standalone cold read. A leaked old artifact or a clip is an error.
    def guard(event,args):
        if event!='open' or not isinstance(args[0],str):
            return
        path=Path(args[0]).resolve()
        if path.is_relative_to(out) or path.is_relative_to(folder) or path.is_relative_to(sys.prefix):
            return
        if path.suffix in ('.npy','.npz','.bin','.json','.csv','.body','.mesh','.solver','.txt'):
            raise RuntimeError('out-of-package read '+str(path))
    sys.addaudithook(guard)
    out.mkdir()
    package=Package(folder)
    rows=[export(package,uid,out) for uid in package.sets]
    with (out/'restored.csv').open('w') as fp:
        writer=csv.DictWriter(fp,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (out/'room/wardrobe.txt').write_text(''.join(f'{k}|{k}\n' for k in package.sets))
    plan=[]
    for k in package.sets:
        plan.append(f'{k}_read {k} stand full all record 2 4 4 1 1 0 0 0 999\n')
        if k!='W09':
            proxy='stance' if k=='W09_W44' else 'all'
            plan.append(f'{k}_settle {k} stand full {proxy} base 37 4 4 1 1 0 3 0 999\n')
    (out/'main/plan.txt').write_text(''.join(plan))
    print('restored',len(rows),'states from',len(package.files),'components')

if __name__=='__main__':
    restore(*[Path(p) for p in sys.argv[1:]])
