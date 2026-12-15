"""Compare break-in, final shape and the diagnostic preview with merged seams."""
from pathlib import Path
from collections import defaultdict
import csv
import hashlib
import json
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


def table(name, rows):
    with (out/name).open('w') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def tree(p, tri):
    return BVHTree.FromPolygons(p.tolist(), tri.tolist(), all_triangles=True)


def stitch(case, c, p):
    # Close seams on a copy only. Rest coordinates remain per triangle corner.
    ids = np.arange(len(p))
    for key in c.files:
        if key not in ['tri','rest_mm','start_mm']:
            for i,j in c[key]:
                ids[ids==ids[j]] = ids[i]
    _,index,count = np.unique(ids,return_inverse=True,return_counts=True)
    tri = index[c['tri']]
    v = np.stack([np.bincount(index,weights=a)/count for a in p.T],axis=1)
    e = np.concatenate([tri[:,[k,k-1]] for k in range(3)])
    assert len(np.unique(e,axis=0))==len(e), 'Inconsistent winding'
    assert len(v)-len(np.unique(np.sort(e,axis=1),axis=0))+len(tri)==-2
    mesh = tree(v,tri)
    hits = collider.overlap(mesh)
    crossing = [(a,b) for a,b in mesh.overlap(mesh) if a<b and not set(tri[a])&set(tri[b])]
    uv = c['rest_mm'][c['tri']]
    np.savez_compressed(out/(case+'.npz'), vertices_m=v,tri=tri,corner_rest_mm=uv,
                        original_to_joined=index,body_hits=hits,crossing=crossing)
    lengths = np.linalg.norm(v[tri]-np.roll(v[tri],1,axis=1),axis=2)
    ref = np.linalg.norm(uv-np.roll(uv,1,axis=1),axis=2)
    return len(hits),len(crossing),round(float((1000*lengths/ref).max()),4)


def analyze(d, case):
    meta=json.loads((d/'input.json').read_text())
    profile=int(meta['size'])
    rows=[json.loads(line) for line in (d/'measurements.jsonl').read_text().splitlines()]
    frames=np.load(d/'motion_m.npy',mmap_mode='r')
    assert len(frames)==120 and [r['frame'] for r in rows]==list(range(1,121))
    assert rows[0]['body']==rows[0]['self_pairs']==0
    c=np.load(d/'cut.npz')
    ref=np.load(base/f'Teagan_{profile}_repeat_1/cut.npz')
    assert c.files==ref.files
    for key in c.files:
        if key!='start_mm':
            np.testing.assert_array_equal(c[key],ref[key])
        if key not in ['tri','rest_mm','start_mm']:
            np.testing.assert_array_equal(c['start_mm'][c[key]],ref['start_mm'][c[key]])
    changed=np.abs(c['start_mm']-ref['start_mm'])
    assert abs(changed.max()-meta['shift_mm'])<1e-6 and not changed[:,[0,2]].any()
    t=c['tri']
    uv=c['rest_mm'][t]
    inv=np.linalg.inv(uv[:,1:]-uv[:,:1])
    area=np.abs(np.linalg.det(uv[:,1:]-uv[:,:1]))/2
    e=np.unique(np.sort(np.concatenate([t[:,[i,i-1]] for i in range(3)]),axis=1),axis=0)
    i,j=e.T
    length=np.linalg.norm(c['rest_mm'][i]-c['rest_mm'][j],axis=1)
    # The same front-panel edges in all 32 comparisons, tracked by their initial positions.
    a,b=meta['pieces']['front']
    mid=ref['start_mm'][e].mean(1)
    bust=(i>=a)&(j<b)&(abs(mid[:,0])<145)&(abs(mid[:,2]-410)<65)
    peaks=[]
    for frame,p in enumerate(frames,1):
        ratio=1000*np.linalg.norm(p[i]-p[j],axis=1)/length
        assert abs(ratio.max()-rows[frame-1]['edge'][3])<.001
        peaks.append(ratio[bust].max())
    end=rows[-1]
    last=frames[-1]
    grad=inv@((last[t[:,1:]]-last[t[:,0,None]])*1000)
    sv=np.linalg.svd(grad,compute_uv=False)
    move=1000*np.linalg.norm(np.diff(frames[-31:],axis=0),axis=2)
    joined_body,joined_self,joined_peak=stitch(case,c,last)
    def pct(fraction):
        return round(100*float(fraction),2)
    return dict(case=case,profile=profile,body_frames=sum(r['body']>0 for r in rows),
                remote_frames=sum(r['non_neighbor']>0 for r in rows),
                end_body=end['body'],end_self_all=end['self_pairs'],end_remote=end['non_neighbor'],
                seam_mm=end['seam_mm'][3],edge_p05=end['edge'][0],edge_p95=end['edge'][2],
                edge_max=end['edge'][3],bust_start=round(peaks[0],4),
                bust_peak_after_start=round(max(peaks[1:]),4),bust_end=round(peaks[-1],4),
                area_over_120pct=pct(area[sv[:,0]>1.2].sum()/area.sum()),
                min_principal=round(float(sv.min()),4),max_principal=round(float(sv.max()),4),
                step_median_mm=round(float(np.median(move)),5),
                step_p95_mm=round(float(np.percentile(move,95)),5),
                joined_body=joined_body,joined_self=joined_self,joined_max=joined_peak)


avatar,base,contact,response,transfer,damping,loads,isolate,out=map(Path,sys.argv[sys.argv.index('--')+1:])
out.mkdir(exist_ok=False,parents=True)
collider=tree(np.load(avatar/'A.npz')['vertices_cm']*.01,np.load(avatar/'topology.npz')['faces'])
results=[]
checks=[]
for root,pattern,total in ((contact,'shift_*_1',6),(response,'mass_*_1',2),(transfer,'Teagan_*_1',2),(damping,'damping_off_1',1)):
    cases=sorted(d for d in root.glob(pattern) if d.is_dir())
    assert len(cases)==total
    for d in cases:
        case=d.name[:-2]
        for n in (1,2,3):
            run=root/f'{case}_{n}'
            digest=hashlib.sha256((run/'motion_m.npy').read_bytes()).hexdigest()
            checks.append(dict(case=case,repeat=n,motion_sha256=digest))
        assert len({r['motion_sha256'] for r in checks[-3:]})==1, 'Report repeats separately'
        results.append(analyze(d,case))
table('motion.csv',checks)
table('response.csv',results)
samples=defaultdict(list)
with (loads/'data/samples.csv').open() as f:
    for r in csv.DictReader(f):
        samples[r['scene_g'],r['case']].append(r)
assert len(samples)==58
table('loads.csv',[dict(**r[-1],complete=len(r)==120) for r in samples.values()])
print(len(checks),'runs,',len(samples),'coupons',flush=True)
with (isolate/'data/samples.csv').open() as f:
    controls=[row for row in csv.DictReader(f) if row['frame']=='120']
assert len(controls)==36
table('bending.csv',controls)
