"""Check the corrected topology against the retained development run at material coordinates."""
from pipeline import c,styles,verify,write,Path,sys,np,json
before,after=map(Path,sys.argv[1:])
out=c.fresh('Simon_34_orientation_audit')
print(out)
(out/'sources.txt').write_text('\n'.join(sys.argv[1:]))
rows=[]
def duplicates(t):
    edges=np.vstack([t[:,[i,i-1]] for i in range(3)])
    return len(edges)-len(np.unique(edges,axis=0))
for k in styles:
    hashes=set()
    for i in range(1,4):
        src=after/f'{k}_{i}'
        verify(src)
        hashes.add(c.sha(src/'item.json'))
    assert len(hashes)==1
    a,b=[np.load(p/(k+'_1')/'paths/34.npz') for p in (before,after)]
    for n in ('uv','idx'):assert np.array_equal(a[n],b[n])
    assert np.array_equal(np.sort(a['panels'],axis=1),np.sort(b['panels'],axis=1))
    uv=a['uv']
    x,y=[g['x'][g['idx']] for g in (a,b)]
    delta=np.linalg.norm(x-y,axis=1)*10
    j=delta.argmax()
    meta=json.loads((after/(k+'_1')/'assembled/cache/34/index.json').read_text())
    panel=next(k for k,(l,r) in meta['simulation']['pieces'].items() if l<=j<r)
    rows.append(dict(style=k,duplicate_before=duplicates(a['tri']),duplicate_after=duplicates(b['tri']),
       median_mm=np.median(delta),p95_mm=np.percentile(delta,95),peak_mm=delta[j],piece=panel,
       x_mm=uv[j,0]*10,y_mm=uv[j,1]*10,unique_products=len(hashes)))
    assert not duplicates(b['tri'])
write(out/'orientation.csv',rows)
