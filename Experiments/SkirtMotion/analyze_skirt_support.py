"""Keep the exact material diagnostic of 8.3 and split overstretched area at the hip."""
import importlib.util
import numpy as np
spec=importlib.util.spec_from_file_location('release_metrics','Experiments/GarmentRelease/analyze.py')
release=importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
def material_metrics(g,x):
    result=release.metrics(g,x)
    uv=g['uv'][g['panels']]
    delta=uv[:,1:]-uv[:,:1]
    areas=abs(np.linalg.det(delta))
    y=x[g['tri']].astype(float)
    strain=np.linalg.norm(np.linalg.inv(delta)@(y[:,1:]-y[:,:1]),axis=2)/g['scale']
    v=np.roll(uv,-1,axis=1)-uv
    lengths=np.linalg.norm(np.roll(y,-1,axis=1)-y,axis=2)
    edge=lengths/np.linalg.norm(v*g['scale'],axis=2)
    above=np.maximum(strain.max(1),edge.max(1))>1
    assert abs(100*areas[above].sum()/areas.sum()-result['over_pct'])<1e-6
    h=uv[:,:,1].mean(1)
    for name,mask in [('waist',h<6),('hip',(h>=6)&(h<20)),('lower',h>=20)]:
        result[name+'_over_pct']=100*areas[above&mask].sum()/areas[mask].sum()
    return result
