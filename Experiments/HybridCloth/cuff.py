"""Measure rotation of the actual cuff relative to the same pose without slide."""
from pathlib import Path
import sys
import csv
import numpy as np

cache,report,out,source=map(Path,sys.argv[1:])
runs={(r['track'],r['size'],r['mode']):cache.parent/r['run']
      for r in csv.DictReader(open(report/'sources.csv'))}
with open(out/'cuff.csv','w') as fd:
    w=csv.writer(fd,lineterminator='\n')
    w.writerow(['size','base','mode','frame','rotation_deg','axis_mm'])
    for size in ['32','34']:
        g=np.load(cache/(size+'.npz'))
        sk=np.load(source/'skeleton.npz')
        r=sk['poses'][:,sk['labels'].tolist().index('wrist.L'),:3,:3]
        axis=g['axis']
        edges=np.vstack([g['tri'][:,[i,i-1]] for i in range(3)])
        e,n=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
        rim=np.unique(e[n==1])
        cuff=rim[g['x'][rim,0]>30]
        def coords(mode):
            x=np.memmap(runs['common',size,mode]/'trace_1.bin',mode='r',dtype='f').reshape(721,-1,3)
            y=x[:,cuff]@r
            center=y.mean(1)
            u=y-center[:,None]
            return u-(u@axis)[:,:,None]*axis,center
        for ref,mode in [('raw','slide'),('pose','glide')]:
            p,a=coords(ref)
            q,b=coords(mode)
            angle=np.rad2deg(np.arctan2((np.cross(p,q)@axis).sum(1),(p*q).sum((1,2))))
            for i in (0,300,360,420,435,450,480,720):
                w.writerow([size,ref,mode,i,round(float(angle[i]),5),round(float(10*(a[i]-b[i])@axis),5)])
