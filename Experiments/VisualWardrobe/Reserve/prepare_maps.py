"""Separate material coordinates, motion control and compressible depth."""
import ctypes as ct
import json
import os
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from sections import measure

sf=Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX'
sys.path[:0]=[str(sf/'AdaptiveCore'),str(sf/'BodyRig')]
from maps import config,fields
from validate import closest,read,table,lib
from model import profile,compression


def skin_clearance(reserve,points):
    f=np.ascontiguousarray(reserve['f'],dtype='i')
    v=np.ascontiguousarray(reserve['v'],dtype='d')
    gap=-closest(v,f,points)[0]
    # On concave edges a nearest face can suggest a false penetration. Only
    # reverse the sign if the full closed shell confirms an exterior point.
    ids=np.flatnonzero(gap<0)
    if len(ids):
        query=np.ascontiguousarray(points[ids],dtype='d')
        winding=np.empty(len(ids))
        array=np.ctypeslib.ndpointer
        evaluate=lib['winding']
        evaluate.argtypes=[ct.c_int,array(np.int32,2,flags='C_CONTIGUOUS'),
                              array(np.float64,2,flags='C_CONTIGUOUS'),ct.c_int,
                              array(np.float64,2,flags='C_CONTIGUOUS'),array(np.float64,1,flags='C_CONTIGUOUS')]
        evaluate.restype=None
        evaluate(len(f),f,v,len(ids),query,winding)
        outside=np.abs(winding)<.1
        print('clearance signs',list(zip(ids.tolist(),gap[ids].tolist(),winding.tolist())),flush=True)
        gap[ids[outside]]*=-1
    return gap


def controls(w,mobility,depth,clearance):
    return w@mobility,np.minimum(w@depth,np.maximum(clearance,0))


def build(src,root,bodies,calibration=None):
    out=root/'summary'
    out.mkdir(exist_ok=True)
    s=np.load(src/'stencil.npz')
    baseline=np.load(Path(os.environ['SF70'])/'rig.npz')
    if calibration is None:
        template=read('S')
    else:
        template=baseline
        ref_gap=calibration['gap_mm']
        ref_height=float(calibration['height_cm'])
    params=config()
    base=fields(template,template,params)
    np.testing.assert_array_equal(base['region_weights'],baseline['region_weights'])
    zones=base['zones']
    refine=csr_matrix((s['weight'],s['ids'],s['start']),shape=(68558,13718))
    w=refine@base['region_weights']
    np.testing.assert_allclose(w.sum(1),1,atol=1e-6,rtol=0)
    maps=[]
    cuts=[]
    anchors=[]
    tests=[]
    for b in bodies:
        folder=root/b
        rig=read(b)
        np.testing.assert_array_equal(rig['faces'],template['faces'])
        dense=dict(np.load(src/b/'dense.npz'))
        reserve=dict(np.load(folder/'Reserve.npz'))
        np.testing.assert_allclose(refine@rig['vertices_cm'],dense['vertices_cm'],atol=1.e-7,rtol=0)
        clearance=skin_clearance(reserve,dense['vertices_cm']*10)
        assert (clearance[w[:,1:].sum(1)>0]>0).all()
        height=json.loads((src/b/'profile.json').read_text())['height_cm']
        if calibration is None and b=='S':
            ref_gap,ref_height=clearance,height
        c=np.load(folder/'maps.npz')
        np.testing.assert_allclose(c['compression'],compression(rig,profile())['compression'],atol=1.e-6)
        erosion=refine@c['compression']
        exclusion=refine@c['exclude']
        factors=np.ones(len(zones))
        mobile=np.array([p['mobility'] for p in params.values()])
        depth=np.array([p['depth_mm'] for p in params.values()],float)
        masks={}
        for key in dict.fromkeys(k.split('.')[0] for k in zones[1:]):
            cols=np.char.startswith(zones,key)
            mask=w[:,cols].sum(1)>.35
            masks[key]=mask
            # Freeze the SF7 calibration once. Neither slider reads the other.
            factors[cols]=min(1,np.median(clearance[mask])/np.median(ref_gap[mask])*ref_height/height)
        m=mobile*factors**(2/3)
        depth*=factors
        mobility,depth_mm=controls(w,m,depth,clearance)
        assert np.all((mobility>=0)&(mobility<=1+1e-6)) and np.all(depth_mm>=0)
        assert np.all(depth_mm<=np.maximum(clearance,0))
        for key,mask in masks.items():
            cols=np.char.startswith(zones,key)
            maps.append(dict(body=b,region=key,vertices=int(mask.sum()),factor=factors[cols][0],
                gap_min_mm=clearance[mask].min(),gap_median_mm=np.median(clearance[mask]),
                erosion_median=np.median(erosion[mask]),mobility_median=np.median(mobility[mask]),
                depth_median_mm=np.median(depth_mm[mask])))
            reduce_m=m.copy()
            reduce_m[cols]*=.5
            reduce_d=depth.copy()
            reduce_d[cols]*=.5
            a,b0=controls(w,reduce_m,depth,clearance)
            a0,b1=controls(w,m,reduce_d,clearance)
            np.testing.assert_array_equal(a0,mobility)
            np.testing.assert_array_equal(b0,depth_mm)
            assert (a<mobility).any() and (b1<depth_mm).any()
            tests.append(dict(body=b,region=key,mobility_changes=int((a<mobility).sum()),
                depth_changes=int((b1<depth_mm).sum()),cross_changes=int((a0!=mobility).sum()+(b0!=depth_mm).sum())))
        axes,marks=measure(b,folder,rig,dense,reserve)
        cuts.extend(axes)
        anchors.extend(marks)
        np.savez_compressed(folder/'controls.npz',zones=zones,region_weights=w.astype('f'),
            mobility=mobility.astype('f'),depth_mm=depth_mm.astype('f'),gap_mm=clearance.astype('f'),
            mobility_coeff=m,depth_coeff_mm=depth,scale=factors,compression=erosion.astype('f'),
            exclude=exclusion.astype('f'),compression_zones=c['regions'],
            compression_weights=(refine@c['weights_compression']).astype('f'))
        print(b,len(axes),len(marks),len(mobility),flush=True)
    for name,records in [('sections',cuts),('landmarks',anchors),('regions',maps),('independence',tests)]:
        table(out/f'{name}.csv',records)


if __name__=='__main__':
    build(Path(os.environ['P0']),Path.cwd(),sys.argv[1:])
