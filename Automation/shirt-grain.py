"""Export normalized material derivatives per triangle from the sewn rest pattern."""
import sys,json
from pathlib import Path
import numpy as np
case,pattern=map(Path,sys.argv[1:])
g=np.load(case/'shirt.npz')
r=g['rest'][g['faces']].astype(float)
theta=np.radians(json.loads(pattern.read_text())['sleeve']['slope_degrees'])
grain={'front':[0,1],'back':[0,1]}
for key in ('front','back'):
    grain['L_'+key]=[np.cos(theta),-np.sin(theta)]
    grain['R_'+key]=[-np.cos(theta),-np.sin(theta)]
a=np.array([grain[n] for n in g['pieces']])[g['part']]
basis=np.stack((a,a[:,::-1]*[1,-1]),axis=1)
fit=json.loads((case/'fit.json').read_text())
assert fit['check']=='edge_and_grain'
limit=1+np.array([fit['along'],fit['across']])
coeff=(basis@np.linalg.inv(r[:,1:]-r[:,:1]))/limit[None,:,None]
np.testing.assert_allclose((coeff@(r[:,1:]-r[:,:1]))*limit[None,:,None],basis,atol=1e-7)
coeff.astype('<f4').tofile(case/'grain.bin')
