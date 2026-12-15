"""Extract the same stitched reference on A for both placement methods. Units cm."""
import sys,json,hashlib,csv
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
rows,stage1,simon,materials,d=map(Path,sys.argv[sys.argv.index('--')+1:])
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
cases=list(csv.DictReader(rows.open()))
assert len(cases)==80 and len({(r['id'],r['garment'],r['size']) for r in cases})==80
profiles=json.loads(materials.read_text())
anchors={}
for row in cases:
    label=row['id']
    path=Path(row['avatar'])
    assert (path/'profile.txt').read_text().strip()==label
    assert sha(path/'A.npz')==row['body_sha256']
    assert sha(path/'topology.npz')==row['topology_sha256']==cases[0]['topology_sha256']
    assert sha(Path(row['pattern']))==row['pattern_sha256']
    anchors[label]=path
    assert row['closure']==('closed' if row['garment']=='simon' else 'none')
a=np.load(anchors['A']/'A.npz')['vertices_cm']
faces=np.load(anchors['A']/'topology.npz')['faces']
ref=BVHTree.FromPolygons(a.tolist(),faces.tolist(),all_triangles=True)
def nearest(p):
    q,_,i,_=ref.find_nearest(tuple(p))
    ids=faces[i]
    u,v=np.linalg.lstsq((a[ids[1:]]-a[ids[0]]).T,np.asarray(q)-a[ids[0]],rcond=None)[0]
    return ids,[1-u-v,u,v]
for row in cases:
    if row['id']!='A':continue
    shirt=row['garment']=='simon'
    key=row['garment']+row['size']
    src=simon if shirt else stage1/row['size']
    m=json.loads((src/'index.json').read_text())
    assert (m['body'],m['topology'],m['pattern'])==(row['body_sha256'],row['topology_sha256'],row['pattern_sha256'])
    assert sha(src/'placement.npz')==m['data']
    assert all(r['pattern_sha256']==m['pattern'] for r in cases if r['garment']+r['size']==key)
    g=np.load(src/'placement.npz')
    pieces=m['simulation']['pieces']
    seams={k:g[k] for k in g.files if k.endswith(('+','-'))}
    if shirt:assert len(seams['buttons+'])==8
    ids=np.arange(len(g['positions_m']))
    for pairs in seams.values():
        for i,j in pairs:ids[ids==ids[j]]=ids[i]
    _,idx,count=np.unique(ids,return_inverse=True,return_counts=True)
    base=np.column_stack([np.bincount(idx,weights=t)/count for t in (g['positions_m'].astype(float)*100).T])
    binding,weights=map(np.array,zip(*map(nearest,base)))
    panels=g['tri']
    tri=idx[panels].astype('i')
    uv=g['rest_mm']*.1
    cloth=profiles['woven' if shirt else 'cotton']
    scale=1+np.array([cloth['across'],cloth['along']])
    flat=uv[panels]
    delta=flat[:,1:]-flat[:,:1]
    inv=np.linalg.inv(delta)
    coeff=inv/scale[None,:,None]
    gradient=np.concatenate([-coeff.sum(2,keepdims=True),coeff],axis=2)
    raw=np.stack([panels.ravel(),np.roll(panels,-1,1).ravel()],axis=1)
    edges,order,freq=np.unique(np.sort(idx[raw],axis=1),axis=0,return_inverse=True,return_counts=True)
    assert freq.max()==2 and (edges[:,0]!=edges[:,1]).all()
    cap=np.full(len(edges),np.inf)
    np.minimum.at(cap,order.ravel(),np.linalg.norm((uv[raw[:,1]]-uv[raw[:,0]])*scale,axis=1))
    assert cap.min()>0 and np.isfinite(cap).all()
    shared=np.unique(np.sort(raw,axis=1),axis=0,return_counts=True,return_inverse=True)
    seam=np.zeros(len(edges),bool)
    seam[order.ravel()[shared[2][shared[1].ravel()]==1]]=True
    seam &= freq==2
    support=[];rings={}
    for sign,name in [('+','left'),('-','right')]:
        shoulder=idx[seams['shoulder'+sign][:,0]]
        support.extend(shoulder[1:4])
        lo,hi=pieces[('cuff' if shirt else 'sleeve')+sign]
        verts=np.arange(lo,hi)
        rim=idx[verts[np.isclose(uv[verts,1],uv[verts,1].max())]]
        if rim[-1]==rim[0]:rim=rim[:-1]
        assert len(rim)>5
        rings[name]=rim
    boundary=edges[freq==1]
    if shirt:
        rings['neck']=idx[seams['stand+'][:,0]]
    else:
        neck_edges=boundary[(base[boundary,2]>48).all(1)]
        ring=[neck_edges[0,0],neck_edges[0,1]]
        while len(ring)<len(neck_edges):
            nxt=[i for e in neck_edges if ring[-1] in e for i in e if i not in ring]
            assert len(nxt)==1
            ring.append(nxt[0])
        rings['neck']=np.array(ring)
    edge_id={tuple(e):i for i,e in enumerate(edges)}
    for region,rim in list(rings.items()):
        pairs=list(zip(rim[:-1],rim[1:]))
        if not (shirt and region=='neck'):pairs.append((rim[-1],rim[0]))
        q=np.array([edge_id[tuple(sorted(pair))] for pair in pairs])
        if region!='neck' or not shirt:assert (freq[q]==1).all()
        rings[region+'_edges']=q
    np.savez(d/(key+'.npz'),base=base,binding=binding,weights=weights,idx=idx,panels=panels,
        tri=tri,uv=uv,edges=edges.astype('i'),seam=seam,cap=cap,scale=scale,gradient=gradient,
        support=np.array(support,'i'),**rings)
    print(key,len(base),len(tri),seam.sum(),[(k,len(v)) for k,v in rings.items()],flush=True)
