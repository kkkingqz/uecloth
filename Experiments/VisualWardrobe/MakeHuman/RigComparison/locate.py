"""Which known failures can the breast bones influence directly?"""
import ctypes as ct
from pathlib import Path
import sys
import numpy as np
from package_io import Package, mapping
from costs import read, save
from kinematics import weight
from DressedMotion.audit import strain


def inspect(root,variant):
    body = variant[0]
    package = Package(root/body/'fit/package')
    rig = package.get('body')
    fn = ct.CDLL(str(root/'location.so')).touched
    fn.restype = None
    fn.argtypes = [ct.c_int,ct.c_void_p,ct.c_void_p]*2+[ct.c_void_p]
    faces = np.ascontiguousarray(rig['faces'],'i')
    influence = weight(rig,'L')+weight(rig,'R')
    weighted = influence[faces].max(1)>0
    regions = rig['region_weights'][faces].mean(1).argmax(1)
    names = rig['zones']
    rows = []
    for uid in (['W09_W21'] if '_' in variant else ['W09','W21','W09_W21']):
        dst = root/variant/'live'/(uid+'_fast0')
        skin = np.load(dst/'skin.npy',mmap_mode='r')
        shown = np.load(dst/'shown.npy',mmap_mode='r')
        trace = read(dst/'geometry.csv')
        start = 0
        for index,code in enumerate(reversed(uid.split('_'))):
            g = package.get('item_'+code)
            fit = package.get('fit_'+code)
            f = np.ascontiguousarray(g['f'],'i')
            count = len(fit['pin'])
            near = (mapping(fit,'bind')@influence)[f].max(1)>0
            hits = np.zeros(len(faces),'i')
            for stage in ('guide','display'):
                points = shown if stage=='display' else np.load(dst/'guide.npy',mmap_mode='r')
                exceed = np.zeros(len(f),'i')
                frames = 0
                for r in trace:
                    i = int(r['tick'])
                    if i<36 or r['stage']!=stage:
                        continue
                    pairs = int(r['body_top' if index else 'body_outer']) if stage=='display' else 0
                    if not pairs and float(r['limit'])<1.:
                        continue
                    xyz = np.ascontiguousarray(points[i,start:start+count],float)*1000
                    if pairs:
                        x = np.ascontiguousarray(skin[i],float)*1000
                        touched = np.zeros_like(hits)
                        fn(len(faces),faces.ctypes.data,x.ctypes.data,len(f),f.ctypes.data,xyz.ctypes.data,touched.ctypes.data)
                        assert touched.sum()==pairs
                        hits+=touched
                        frames+=1
                    exceed+=(strain(g,xyz)>g['hard_ratio']).any(1)
                common = dict(variant=variant,uid=uid,code=code,stage=stage,
                              over=int(exceed.sum()),over_weighted=int(exceed[near].sum()),
                              over_pins=int(exceed[fit['pin'][f].all(1)].sum()))
                rows.append(dict(**common,hit_frames=frames,hit_pairs=int(hits.sum()),
                                 hit_weighted=int(hits[weighted].sum()),
                                 **{str(k):int(hits[regions==j].sum()) for j,k in enumerate(names)}))
            start+=count
    save(root/variant/'location.csv',rows)


if __name__=='__main__':
    for variant in sys.argv[2:]:
        inspect(Path(sys.argv[1]),variant)
