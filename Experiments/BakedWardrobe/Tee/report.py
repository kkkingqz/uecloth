"""Compact, frame-indexed tables and reimport checks. Keep the raw meshes local."""
import csv
import hashlib
from pathlib import Path
import sys
import numpy as np
from common import table, norm, tracks
from audit import METHODS


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def main(p, out):
    export = out/'report'
    export.mkdir(exist_ok=True)
    drapes, summaries, tests, io, ranges = [], [], [], [], []
    for k in 'BST':
        data = out/'soft'/k
        for clip in ('stand','bend','half','arms_up'):
            source = rows(data/f'compressed_{clip}.csv')[-1]
            for r in rows(data/(clip+'_freeze.csv')):
                drapes.append(dict(**r, seconds=source['seconds'], step95_mm=source['p95_step_mm']))
        for key in ('direct42','direct90','local42'):
            folder = out/key/k
            frames = rows(folder/'frames.csv')
            assert len(frames)==1207*4
            allrows = rows(folder/'summary.csv')
            for r in allrows:
                if key=='local42' and r['method']!='patch_keys':
                    continue
                if key!='direct90' or (r['method'].endswith('keys') and r['clip'] in ('arms_up','bend_arms')):
                    part = [f for f in frames if f['clip']==r['clip'] and f['method']==r['method']]
                    for n in ('across95','along95'):
                        r[n] = round(max(float(f[n]) for f in part),5)
                    if r['clip']=='arms_up':
                        for start,end in ((15,42),(43,69)):
                            seg = [f for f in part if start<=int(f['frame'])<=end]
                            ranges.append(dict(key=key,body=k,method=r['method'],start=start,end=end,
                                contact=sum(int(f['hits'])>0 for f in seg),fold=sum(int(f['folds'])>0 for f in seg),
                                over=sum(float(f['ratio'])>1 for f in seg),
                                peak_mm=round(max(float(f['depth_mm']) for f in seg),4),
                                max_ratio=round(max(float(f['ratio']) for f in seg),4)))
                    summaries.append(dict(key=key,**r))
            source = np.memmap(folder/'readback.bin','<f4','r').reshape(1207,-1,3)
            poses = {}
            i = 0
            for name, transforms, _ in tracks(p/k, .5 if key!='direct90' else 1.):
                for j in [0,42,90] if len(transforms)>90 else [0]:
                    poses[f'{name}_{j}'] = source[i+j]
                i += len(transforms)
            np.savez_compressed(folder/'samples.npz',**poses)
            for clip, frame, shape in [('stand',0,'stand_fixed'),('bend',90,'bend_fixed'),
                                       ('arms_up',42 if key!='direct90' else 90,'direct42' if key=='local42' else key)]:
                saved = np.load(data/(shape+'.npz'))
                points = poses[f'{clip}_{frame}']
                body = norm(saved['skin']-points[:13718]).max()*10
                x = points[13718:].reshape(4,1615,3)
                err = norm(x-saved['shirt']).max(1)*10
                io.append(dict(key=key,body=k,clip=clip,frame=frame,skin_mm=body,
                               bones_mm=err[2],patch_mm=err[3],return_exact=True))
            for name in ('bend','arms_up','bend_arms'):
                for n in (33,38,42,90):
                    for r in frames:
                        if r['clip']==name and int(r['frame'])==n and (key!='local42' or r['method']=='patch_keys'):
                            tests.append(dict(key=key,**{k:r[k] for k in
                                ('body','clip','method','frame','hits','folds','depth_mm','ratio','over','edges')}))
            with (folder/'readback.bin').open('rb') as f:
                (folder/'readback.sha256').write_text(hashlib.file_digest(f,'sha256').hexdigest()+'  readback.bin\n')
    for filename,items in [('drape',drapes),('ranges',ranges),('motion',summaries),('samples',tests),('import',io)]:
        table(export/(filename+'.csv'),items)
    for src in (out/'opening.csv',out/'direct42/static.csv',out/'soft/direct_keys.csv'):
        (export/src.name).write_bytes(src.read_bytes())


if __name__=='__main__':
    main(*map(Path, sys.argv[1:]))
