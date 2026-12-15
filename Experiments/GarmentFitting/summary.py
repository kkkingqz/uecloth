"""Summarize Blender runs and two geometric donning probes. No pass/fail thresholds."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from panels import contours

avatar,series,dest=map(Path,sys.argv[1:4])
dest.mkdir(exist_ok=True,parents=True)


def table(name,rows):
    with (dest/name).open('w') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def envelope(v,faces,origin,normal,levels):
    # Convex tape around a planar section, including separate fingers.
    z=normal/np.linalg.norm(normal)
    y=np.cross(z,[1,0,0])
    y/=np.linalg.norm(y)
    p=(v-origin)@np.array([np.cross(y,z),y,z]).T
    e=np.unique(np.sort(np.concatenate([faces[:,[j,j-1]] for j in range(3)]),axis=1),axis=0)
    a,b=p[e.T]
    def chain(points):
        h=[]
        for c in points:
            while len(h)>1:
                u,w=h[-2:]
                if (w[0]-u[0])*(c[1]-u[1])>(w[1]-u[1])*(c[0]-u[0]):
                    break
                h.pop()
            h.append(c)
        return h[:-1]
    result=[]
    for level in levels:
        use=(a[:,2]<level)!=(b[:,2]<level)
        l,r=a[use],b[use]
        s=l+(r-l)*((level-l[:,2])/(r[:,2]-l[:,2]))[:,None]
        points=sorted(map(tuple,s[:,:2]))
        if len(points)<3:
            continue
        hull=np.array(chain(points)+chain(points[::-1]))
        result.append((np.linalg.norm(np.roll(hull,1,axis=0)-hull,axis=1).sum(),level))
    return max(result)


body=np.load(avatar/'A.npz')
top=np.load(avatar/'topology.npz')
v=body['vertices_cm']*10
f=top['faces']
joints=dict(zip(top['labels'],body['bone_heads_cm']*10))
head,head_z=envelope(v,f,0,np.array([0.,0.,1.]),range(680,850))
wrist=joints['wrist.L']
hand_faces=f[(v[f,0]>350).all(1)]
hand,offset=envelope(v,hand_faces,wrist,joints['finger3-1.L']-wrist,range(0,181))
print('Head mm, z mm',head,head_z,'Hand mm, distance from wrist mm',hand,offset)
sizes=[]
for size in (30,32,34):
    data=json.loads((series/'drafts'/f'teagan{size}.json').read_text())
    pieces,values=contours(data)
    sizes.append(dict(profile=size,model_chest=data['measurements']['chest'],
                      **{k:round(float(x),2) for k,x in values.items()},
                      head_mm=round(head,2),hand_mm=round(hand,2),
                      neck_delta_pct=round(100*(head/values['neck']-1),2),
                      wrist_delta_pct=round(100*(hand/values['wrist']-1),2)))
table('dimensions.csv',sizes)
runs=[]
for run in sorted(series.glob('Teagan_*')):
    if not (run/'motion_m.npy').exists():
        continue
    meta=json.loads((run/'input.json').read_text())
    hist=[json.loads(line) for line in (run/'measurements.jsonl').read_text().splitlines()]
    motion=np.load(run/'motion_m.npy',mmap_mode='r')
    assert len(hist)==len(motion)==120 and [r['frame'] for r in hist]==list(range(1,121))
    c=np.load(run/'cut.npz')
    tri=c['tri']
    seam=np.unique(np.vstack([c[k] for k in c.files if k not in ('rest_mm','start_mm','tri')]))
    touch=np.isin(tri,seam).any(axis=1)
    last=hist[-1]
    remote=last['non_neighbor']
    away=0
    if remote:
        ids=np.load(run/'pairs-120.npz')['non_neighbor']
        away=int((~touch[ids]).all(axis=1).sum())
    edges=np.concatenate([tri[:,[k,k-1]] for k in range(3)])
    i,j=edges.T
    ratio=np.linalg.norm(motion[-1,i]-motion[-1,j],axis=1)*1000/np.linalg.norm(c['rest_mm'][i]-c['rest_mm'][j],axis=1)
    peak=edges[ratio.argmax()]
    xyz=(motion[-1,peak].mean(0)*1000).round().astype(int)
    assert abs(ratio.max()-last['edge'][3])<.001
    runs.append(dict(profile=meta['size'],repeat=run.name[-1],vertices=meta['vertices'],
                     body_frames=sum(x['body']>0 for x in hist),peak_body=max(x['body'] for x in hist),
                     end_body=last['body'],end_self=last['self_pairs'],end_non_neighbor=remote,
                     end_away_from_seams=away,seam_p95_mm=last['seam_mm'][2],seam_max_mm=last['seam_mm'][3],
                     edge_p95=last['edge'][2],edge_max=last['edge'][3],peak_x=xyz[0],peak_y=xyz[1],peak_z=xyz[2],
                     warp_p95=last['warp'][2],weft_p95=last['weft'][2],
                     median_step_last30_mm=round(float(1000*np.median(np.linalg.norm(np.diff(motion[-31:],axis=0),axis=2))),4),
                     motion_sha256=hashlib.sha256((run/'motion_m.npy').read_bytes()).hexdigest()))
if runs:
    table('runs.csv',runs)
if len(runs)!=9 or len({(row['profile'],row['repeat']) for row in runs})!=9:
    raise ValueError('Incomplete base series')
if len(sys.argv)==5:
    contact=Path(sys.argv[4])
    experiments=[series/'Teagan_32_repeat_1',contact/'no_body',contact/'self_contact']
    summary=[]
    for run in experiments:
        with np.load(experiments[0]/'cut.npz') as orig, np.load(run/'cut.npz') as compare:
            assert orig.files==compare.files
            for key in orig.files:
                np.testing.assert_array_equal(orig[key],compare[key])
        hist=[json.loads(line) for line in (run/'measurements.jsonl').read_text().splitlines()]
        assert len(hist)==120 and all(r['frame']==i+1 for i,r in enumerate(hist))
        last=hist[-1]
        summary.append(dict(mode=run.name,body_frames=sum(x['body']>0 for x in hist),
                            self_frames=sum(x['non_neighbor']>0 for x in hist),
                            self_peak=max(x['non_neighbor'] for x in hist),
                            self_end=last['non_neighbor'],body_end=last['body'],
                            end_seam_max_mm=last['seam_mm'][3],
                            edge_p95=last['edge'][2],edge_max=last['edge'][3]))
    table('contact.csv',summary)
