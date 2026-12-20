"""Measure selected UE1.4.1 variants on the existing Linux Vulkan player."""
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np


def support(path, dest, ratio=100, local=0, hard=False):
    with (path/'support.bin').open('rb') as f:
        h = np.fromfile(f,'<i4',4)
        n = int(h[1])
        pins = np.fromfile(f,'u1',n)
        weight = np.fromfile(f,'<f4',n)
        ids = np.fromfile(f,'<i4',h[2])
        faces = np.fromfile(f,'<i4',h[3]).reshape(-1,3)
    source = path.parents[2] / path.parent.name
    garment = np.load(source / (path.name+'.npz'))
    original = np.where(pins == 0)[0]
    if ratio < 100:
        # Screen actual dynamic DOFs, not mesh decimation. Retain the lowest band.
        order = np.argsort(garment['start'][original,2], kind='stable')
        removed = original[order[round(len(original)*ratio/100):]]
        pins[removed] = 1
        weight[removed] = 0
    if hard:
        weight[pins == 0] = 1
    if local:
        from scipy.spatial import cKDTree
        x = np.load(source/'block0'/path.name/'body.npy', mmap_mode='r')[121]
        cloth = np.load(source/'block0'/path.name/'cloth.npy', mmap_mode='r')[121]
        distance = cKDTree(cloth[pins == 0]).query(x[ids])[0]
        faces = faces[(distance[faces] <= local*.001).any(axis=1)]
        keep, inverse = np.unique(faces, return_inverse=True)
        ids = ids[keep]
        faces = inverse.astype('<i4').reshape(-1,3)
        h[2:] = len(ids), faces.size
    assert faces.size and pins.any() and (pins==0).any()
    with (dest/'support.bin').open('xb') as f:
        for a in (h,pins,weight,ids,faces):
            a.tofile(f)
    return dict(vertices=n, dynamic=int((pins==0).sum()), dynamic_before=len(original),
                skin_points=len(ids), collider_faces=len(faces), transition=int(((weight>0)&(weight<1)).sum()))


def run(matrix, linux, root, item, config, short=False):
    room = root/'Room'
    room.mkdir()
    (room/'bodies.txt').write_text('S|Anny S\nT|Anny T\n')
    counts = {}
    for b in 'ST':
        src = matrix/'Room'/b/item
        dst = room/b/item
        dst.mkdir(parents=True)
        title = (src/'clips.txt').read_text().splitlines()[0].split('|')[2]
        (dst.parent/'wardrobe.txt').write_text(f'{item}|{title}\n')
        for name in ('sf7.bin','clips.txt','color.txt','fabric.txt'):
            (dst/name).symlink_to(src/name)
        counts[b] = support(src,dst,config.get('dynamic',100),config.get('radius',0),config.get('hard',False))
    (root/'setup.json').write_text(json.dumps(counts))
    # Keep game saves and crash files away from the delivered reference.
    app = root.parent/'Linux'
    if not app.exists():
        shutil.copytree(linux, app, ignore=shutil.ignore_patterns('Room','Measurements','Saved'))
    args = [app/'TRP/Binaries/Linux/TRP','TRP',f'-TRPFittingRoom={room}',f'-TRPStudioProfile={root}',
            '-TRPBody=S',f'-TRPGarment={item}','-TRPSkirt=blend','-RenderOffscreen','-vulkan',
            '-windowed','-ResX=1440','-ResY=900','-NoVSync','-unattended','-NoCrashDialog','-stdout',
            '-FullStdOutLogOutput','-NoLogTimes','-nosound','-nosplash',
            '-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0']
    if config.get('eight'):
        args.append('-TRPSkirtEight')
    if short:
        args.append('-TRPStudioSmoke')
    with (root/'run.log').open('x') as f:
        subprocess.run(args,cwd=app,check=True,stdout=f,stderr=subprocess.STDOUT,timeout=1500)
    log = (root/'run.log').read_text(errors='replace')
    for mark in ('TRP_RENDER api=Vulkan','hardware=1 timestamps=1','TRP_STUDIO_COMPLETE'):
        if mark not in log:
            raise RuntimeError('missing ' + mark)
    report = {}
    for body in ('S' if short else 'ST'):
        profile = {}
        for mode in ['reference','live','replay']:
            files = sorted(root.glob(f'{body}_{item}_*_{mode}.csv'))
            assert len(files) == (1 if short else 13)
            a = np.vstack([np.loadtxt(file,delimiter=',',skiprows=1) for file in files])
            assert (a[:,2]>0).all() and len(a)==(61 if short else 2247)
            profile[mode] = dict(gpu_ticks=len(a), **{k:np.percentile(a[:,i],[50,95]).round(3).tolist()
                                  for i,k in enumerate(['frame','gpu','cpu','chaos'],1)})
        report[body] = dict(mesh=counts[body],**profile)
    return report
