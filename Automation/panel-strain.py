"""Recheck accepted edge-based starting configurations in 2D material directions."""
import csv
import json
import sys
from pathlib import Path
import numpy as np

grid, out = (Path(a).resolve() for a in sys.argv[1:])
rows = []
for path in sorted(grid.glob('[A-E]/width-*/*/fit.json')):
    p = path.parent
    spec = json.loads(path.read_text())
    if spec['status']!='ready':
        continue
    g = np.load(p/'shirt.npz')
    params = json.loads((p/'pattern.json').read_text())
    with (p/'fit.bin').open('rb') as stream:
        n, m = np.fromfile(stream,'<i4',2)
        x = np.fromfile(stream,'<f4',3*n).reshape(n,3).astype(float)
        edges = np.fromfile(stream,[('a','<i4'),('b','<i4'),('cap','<f4')])
    assert len(edges)==m
    edge = np.linalg.norm(x[edges['a']]-x[edges['b']],axis=1)/edges['cap']
    assert edge.max()<=1.000001
    tri = g['tri']
    rest = g['flat'][tri].astype(float)
    faces = g['weld'][tri]
    np.testing.assert_array_equal(faces,g['faces'])
    np.testing.assert_allclose(rest,g['rest'][faces],atol=1e-5)
    r = rest[:,1:]-rest[:,:1]
    dx = x[faces[:,1:]]-x[faces[:,:1]]
    theta = np.radians(params['sleeve']['slope_degrees'])
    grain = {'front':[0,1],'back':[0,1]}
    for side, sign in [('L',1),('R',-1)]:
        for panel in ['front','back']:
            grain[side+'_'+panel] = [sign*np.cos(theta),-np.sin(theta)]
    along=np.array([grain[k] for k in g['pieces']])[g['part']]
    axes=np.stack((along,along[:,::-1]*[1,-1]),axis=1)
    # Explicit determinant formula independent of the runtime report's inverse.
    def det(a,b):
        return a[...,0]*b[...,1]-a[...,1]*b[...,0]
    area=det(r[:,0],r[:,1])
    assert min(abs(area))>1e-8
    weights=np.stack((det(axes,r[:,1:2]),det(r[:,0:1],axes)),axis=-1)/area[:,None,None]
    np.testing.assert_allclose(weights@r,axes,atol=1e-10)
    stretch=np.linalg.norm(weights@dx,axis=2)
    limit=1+np.array([spec['along'],spec['across']])
    bad=(stretch>limit+1.e-6).any(1)
    idx=int((stretch/limit).max(1).argmax())
    where=g['pieces'][g['part'][idx]]
    cells=np.array([np.argwhere(g[where]==v)[0] for v in tri[idx]])
    rows.append(dict(body=p.parents[1].name,size=p.parent.name,material=p.name,
        edge_max=round(edge.max(),6),triangles=int(bad.sum()),area_pct=round(100*abs(area[bad]).sum()/abs(area).sum(),4),
        along_max=round(stretch[:,0].max(),5),across_max=round(stretch[:,1].max(),5),
        piece=where,cell_row=cells[:,0].min(),cell_col=cells[:,1].min(),face=idx))
assert len(list(grid.glob('[A-E]/width-*/*/fit.json')))==80 and len(rows)>0
with (out/'starts.csv').open('w') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
