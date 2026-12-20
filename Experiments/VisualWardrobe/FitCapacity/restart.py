"""Fresh SF7 jobs. Use an accepted expanded state, then the original flat lengths."""
from inputs import *


def prepare(dest,b,code,clip,block):
    g,info,r,x,support,geo,cap,y=load(code,b)
    source=matrix/b
    path=source/f'block{block}'
    folder=dest/b
    blockdir=folder/'motion'
    blockdir.mkdir(parents=True)
    q,scale=expand(g,support,y,cap)
    data=dict(np.load(source/(code+'.npz')))
    for k in data:
        if k!='start':
            np.testing.assert_array_equal(data[k],g[k])
    q=(q*.001).astype('f').astype(float)*1000
    hits=geo.pairs(x,[q])[0,:2]
    gap=geo.closest(x,q)[0]
    peak=(strain(g,q)/cap).max()
    print(b,code,clip,scale,hits,gap.min(),peak,flush=True)
    assert scale>1 and not hits.any() and gap.min()>0 and peak<=1
    np.savez(folder/(code+'.npz'),**{**data,'start':q*.001})
    a,n=json.loads((path/'clips.json').read_text())[clip]
    with np.load(path/'targets.npz') as track:
        frames=np.r_[0:121,a:a+n,np.repeat(len(track['m'])-1,71)]
        ids,index=np.unique(track['index'][frames],return_inverse=True)
        p,c=track['p'][ids],track['c'][ids]
        np.testing.assert_allclose(p[index[0]],x*.001,atol=1e-7)
        np.savez(blockdir/'targets.npz',p=p,c=c,index=index,m=track['m'][frames],tail=track['tail'][frames])
    (blockdir/'clips.json').write_text(json.dumps({clip:[121,n]}))


JOBS=[('S','W44','squat',1),('T','W09','arms_up',0),('B','W44','squat',1)]
if __name__=='__main__':
    for job in JOBS:
        prepare(Path(sys.argv[1]),*job)
