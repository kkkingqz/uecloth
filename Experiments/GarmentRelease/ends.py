"""BVH recheck at the two endpoints. Distances are reported in mm."""
import csv,sys,json,time
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from analyze import load,skin,unit,trace,norm,rows

def tree(x,t):return BVHTree.FromPolygons(x.tolist(),t.tolist(),all_triangles=True)
def crossed(mesh,t):
    return {(a,b) for a,b in mesh.overlap(mesh) if a<b and not set(t[a]).intersection(t[b])}
def distance(tree,x):
    out=[]
    for p in x:
        a,n,_,d=tree.find_nearest(tuple(p))
        out.append(-10*d if np.dot(p-a,n)<0 else 10*d)
    return np.array(out)
def winding(pts,axis):
    a=pts-(pts@axis)[:,None]*axis
    b=np.roll(a,-1,axis=0)
    return abs(round(np.arctan2(np.cross(a,b)@axis,(a*b).sum(1)).sum()/(2*np.pi)))
def region(label):
    if label.startswith(('wrist','finger','thumb','hand','palm')):return 'hand'
    if label.startswith('lowerarm'):return 'forearm'
    if label.startswith('upperarm'):return 'arm'
    if label.startswith(('spine','pelvis')):return 'torso'
    if label.startswith(('neck','clavicle','shoulder')):return 'neck'
    return 'other'
def gaps(g,v,x):
    r={}
    for k in ['neck','left','right']:
        pts=x[g[k]]
        j=g['joints']
        if k=='neck':
            axis=np.array([0,0,1.])
            origin=j['neck01']
        else:
            side='L' if k=='left' else 'R'
            origin=j['wrist.'+side]
            axis=unit(origin-j['lowerarm01.'+side])
        samples=np.vstack((pts,x[g['edges'][g[k+'_edges']]].mean(1)))
        gap=distance(v,samples)
        r[k+'_gap']=np.median(abs(gap))
        r[k+'_min']=gap.min()
        r[k+'_winding']=winding(pts-origin,axis)
    r['cuff_gap']=(r['left_gap']+r['right_gap'])/2
    return r
def main(d,out):
    out.mkdir(exist_ok=True)
    sel={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    previous=None
    for key,m,name in rows(d):
        dest=out/(name+'.json')
        if dest.exists():continue
        while not (d/(name+'.csv')).exists() or (d/(name+'.csv')).stat().st_size<10000:
            if 'TRP_RELEASE_FAILED' in (d/'console.log').read_text():raise ValueError('incomplete')
            time.sleep(3)
        if key!=previous:
            r=sel[key]
            g=load(d,key,r)
            faces=g['faces']
            top=np.load(Path(r['avatar'])/'topology.npz')
            bone=np.take_along_axis(top['indices'],top['weights'].argmax(1)[:,None],axis=1).ravel()
            tags=np.array(list(map(region,top['labels'])))[bone]
            rigid=tree(g['body'],faces)
            original=crossed(rigid,faces)
            t=g['tri']
            previous=key
        x,z=trace(d,key,m,name)
        v=tree(skin(g,z[-1]),faces) if int(m) else rigid
        cloth=tree(x[-1],t)
        start=gaps(g,rigid,x[0])
        body=v.overlap(cloth)
        pairs=crossed(cloth,t)
        before=distance(rigid,x[-1])
        after=distance(v,x[-1])
        hit=np.unique([b for b,_ in body]).astype(int)
        which=tags[faces[hit]].ravel()
        result=dict(body_bvh=len(body),fold_bvh=len(pairs),skin_bvh=len(crossed(v,faces)-original),
                    gap_end=np.median(abs(after)),gap95=np.percentile(abs(after),95),
                    through=int((after<0).sum()),inside_original=int((before<0).sum()),
                    gained=int(((before<0)&(after>=0)).sum()),
                    **gaps(g,v,x[-1]),**{'start_'+k:a for k,a in start.items()})
        for k in ['hand','forearm','arm','neck','torso','other']:
            result[k+'_hits']=int(np.sum((tags[faces[hit]]==k).any(1)))
            result[k+'_peak']=float(10*z[-1,tags==k].max(initial=0)) if int(m) else 0.
        tmp=dest.with_suffix('.tmp')
        tmp.write_text(json.dumps(result,default=float))
        tmp.rename(dest)
        print(name,len(body),len(pairs),result['hand_hits'],result['gained'],flush=True)
d,out=map(Path,sys.argv[sys.argv.index('--')+1:])
main(d,out)
