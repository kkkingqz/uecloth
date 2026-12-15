"""Swap the two fitting surfaces while holding each cloth mesh fixed."""
import sys
import json
import csv
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tables import table,norm
fit,out,original=map(Path,sys.argv[sys.argv.index('--')+1:])
faces=np.load(fit/'T0/avatar/topology.npz')['faces'].tolist()
def tree(v,f):
    return BVHTree.FromPolygons(v.tolist(),f,all_triangles=True)
def bvh(label):return tree(np.load(fit/label/'avatar/A.npz')['vertices_cm'],faces)
rigid,soft=bvh('T0'),bvh('S2_T1')
rows=[]
control=np.load(original/'surfaces/30_continuous_120.npz')['vertices_m']*100
for label in ('T0','S2_T1'):
    first=None
    for rep in (1,2,3):
        p=fit/label/str(rep)
        d=np.load(p/'surfaces/30_continuous_120.npz')
        x=d['vertices_m']*100
        tri=d['tri']
        baseline=np.load(fit/'T0/1/panels/cut.npz')
        cut=np.load(p/'panels/cut.npz')
        assert all(np.array_equal(cut[k],baseline[k]) for k in baseline.files)
        if first is None:first=x
        cloth=tree(x,tri.tolist())
        u=d['corner_rest_mm']
        du=u[:,1:]-u[:,:1]
        tv=x[tri]*10
        w,v=(np.linalg.inv(du)@(tv[:,1:]-tv[:,:1])).transpose(1,0,2)
        frames=[json.loads(line) for line in (p/'panels/measurements.jsonl').read_text().splitlines()]
        last=frames[-1]
        delta=norm(control-x)*10
        row=dict(collider=label,repeat=rep,fit_seconds=list(csv.DictReader((p/'times.csv').open()))[0]['seconds'],
                 edge95=last['edge'][2],warp95=np.percentile(norm(v),95),weft95=np.percentile(norm(w),95),
                 seam95_mm=last['seam_mm'][2],remote=last['non_neighbor'],joined_self=len(d['crossing']),
                 vs_first_mm=norm(first-x).max()*10,vs_stage1_rms_mm=np.sqrt(np.mean(delta**2)),vs_stage1_max_mm=delta.max())
        for name,body in [('hard',rigid),('soft',soft)]:
            gaps=[]
            for pt in x:
                q,n,_,dist=body.find_nearest(tuple(pt))
                gaps.append(np.sign((pt-q)@np.asarray(n))*dist*10)
            row.update({name+'_pairs':len(body.overlap(cloth)),name+'_min_mm':min(gaps),
                        name+'_p05_mm':np.percentile(gaps,5),name+'_under_3mm':sum(np.asarray(gaps)<3)})
        rows.append(row)
table(out,'fit',rows)
