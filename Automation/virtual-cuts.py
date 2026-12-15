"""Length of the body/cloth intersection segments in accepted output frames."""
from pathlib import Path
import sys,runpy
import numpy as np
out=Path(sys.argv[1])
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
def cut(a,b):
    # Clip each edge of a against b. Exclude parallel and coplanar cases.
    u,v,w=b
    n=np.cross(v-u,w-u)
    points=[]
    for p,q in zip(a,np.roll(a,-1,axis=0)):
        det=(q-p)@n
        if abs(det)<1e-11:continue
        t=(u-p)@n/det
        if t<0 or t>1:continue
        x=p+t*(q-p)
        if all(np.cross(j-i,x-i)@n>=-1e-10 for i,j in zip(b,np.roll(b,-1,axis=0))):
            points.append(x)
    return points
rows=[]
for source in ('LongLimited','LongLargerLimited'):
    for p in sorted(Path((out/(source+'.path')).read_text().strip()).glob('*-sport')):
        x=audit['trace'](p,'partial')
        mesh=np.load(p/'shirt.npz')
        cloth=mesh['faces']
        names=mesh['pieces'][mesh['part']]
        body=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
        hits=np.loadtxt(p/'partial-hits.csv',delimiter=',',dtype=int)
        hits=hits[(hits[:,1]<26692)&(hits[:,2]>=26692)]
        for t in np.unique(hits[:,0]):
            pairs=hits[hits[:,0]==t,1:]
            lengths=[]
            for i,j in pairs:
                a=x[t,body[i]].astype(float)
                b=x[t,13348+cloth[j-26692]].astype(float)
                pts=np.array(cut(a,b)+cut(b,a))
                assert len(pts)>=2
                lengths.append(np.linalg.norm(pts[:,None]-pts,axis=2).max()*10)
            faces=np.unique(pairs[:,1]-26692)
            rows.append(dict(case=p.name,frame=t,panels='+'.join(np.unique(names[faces])),faces=len(faces),pairs=len(pairs),
                             total_cut_mm=round(sum(lengths),3),max_segment_mm=round(max(lengths),3),
                             first_face=faces[0]))
audit['table'](out/'cuts.csv',rows)
for name in sorted({r['case'] for r in rows}):
    r=[k for k in rows if k['case']==name]
    print(name,'first',r[0]['panels'],r[0]['total_cut_mm'],'peak',max(k['total_cut_mm'] for k in r))
