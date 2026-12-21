"""Localise loop/body crossings in the two matched eight-loop trials."""
from measure import Path, sys, np, matrix, contacts, table, csv


def inspect(out,name):
    src=out/name
    with (out/'data'/(name+'.csv')).open() as fp:
        rows=list(csv.DictReader(fp))
    g=np.load(src/'W49.npz')
    m=dict(np.load(src/'meta.npz'))
    # Only the free guide vertices. Sewn endpoints are part of the skirt.
    m['band']=m['guides'].ravel()
    f=np.load(matrix/'B/rig.npz')['faces']
    ids=np.unique([0,30,46,53,54,55,56,60,90,120,141,145,148,180,248,361,
                   452,542,783,874,964,1025,*range(120,181)])
    with np.load(src/'motion/targets.npz') as z:
        skin=z['p'][z['index'][ids]].astype(float)
    with np.load(src/'motion/W49/trajectory.npz') as z:
        x=z['x'][ids]
        skin[:,z['ids']]=x[:,:len(z['ids'])]
        cloth=x[:,len(z['mass']):].astype(float)
    counts,gaps,_,_=contacts(out/'contact.so',f,g['f'],m,skin*1000.,cloth*1000.)
    for k,hits,gap in zip(ids,counts,gaps):
        assert hits[2]==int(rows[k]['body_loop'])
        low=gap.reshape(8,-1).min(axis=1)
        yield dict(case=name,k=k,loop_body_pairs=hits[2],inward_points=int((gap<0).sum()),
                   **{f'loop_{i}_min_mm':round(d,4) for i,d in enumerate(low)})


if __name__=='__main__':
    out=Path(sys.argv[1])
    table(out/'guides.csv',[r for name in ('RibMotion_B_665','LoopsBoth') for r in inspect(out,name)])
