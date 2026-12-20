"""Create local, animation-free editor inputs and compact audit tables."""
import csv
from pathlib import Path
import re
import shutil
import sys

from editor_input import write
from motions import table


def rows(file):
    with file.open() as stream:
        return list(csv.DictReader(stream))


def collect(root):
    profiles=rows(root/'shapes.csv')
    names=[p['body'] for p in profiles]
    out=root/'summary'
    out.mkdir(exist_ok=True)
    dest=root/'BodyCache'
    write(root,dest,names,poses=False)
    for name in ['input.bin','bones.txt','profiles.txt']+[b+'/body.bin' for b in names]:
        assert (dest/name).read_bytes()==(root/'Editor'/name).read_bytes()
    log=(root/'editor.log').read_text()
    assert 'TRP_BODY_VARIANTS_COMPLETE' in log
    assert re.findall('TRP_PROFILE name=(\\w+)',log)==names
    measurements=re.findall(r'TRP_VARIANT .*?prep_ms=([.\d]+) build_ms=([.\d]+)',log)
    shared=sum((dest/f).stat().st_size for f in ('bones.txt','input.bin'))
    costs=[]
    for p,(prep,build) in zip(profiles,measurements,strict=True):
        b=p['body']
        src=root/b
        _,status,sdf,fit=(src/'shell.status').read_text().split()
        body=dest/b
        shutil.copyfile(src/'profile.json',body/'profile.json')
        if status=='ok':
            for f in ('controls.npz','sections.npz','joints.npz','Reserve.npz'):
                shutil.copyfile(src/f,body/f)
        size=sum(f.stat().st_size for f in body.iterdir())
        costs.append(dict(body=b,shell_stage=status,shape_s=p['shape_s'],tracks_s=p['tracks_s'],
                          sdf_ms=sdf,bind_fit_audit_ms=fit,editor_prepare_ms=prep,editor_build_ms=build,
                          pack_s=(src/'pack_s.txt').read_text().strip() if status=='ok' else '',
                          common_bytes=shared,body_bin_bytes=(body/'body.bin').stat().st_size,body_bytes=size))
    table(out/'costs.csv',costs)
    shutil.copyfile(root/'shapes.csv',out/'shapes.csv')
    for file in ('native','regions','sections','landmarks','independence','joints','replay','motion','clips','remaining'):
        paths=[root/b/'summary'/(file+'.csv') for b in names]
        records=[r for p in paths if p.is_file() for r in rows(p)]
        if records:
            table(out/(file+'.csv'),records)
    for file in ('reserve_geometry','reserve_motions','fitting'):
        paths=[root/b/(file+'.csv') for b in names]
        records=[r for p in paths if p.is_file() for r in rows(p)]
        if records:
            table(out/(file+'.csv'),records)


if __name__=='__main__':
    collect(Path.cwd())
