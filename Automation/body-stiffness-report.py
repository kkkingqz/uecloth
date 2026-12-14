"""Describe the same belt regions and elbow stations across TRP whole-body trials."""
from pathlib import Path
import sys
import numpy as np

for path in map(Path,sys.argv[1:]):
    with (path/'whole.bin').open('rb') as f:
        n,m=np.fromfile(f,'<i4',2)
        body=np.fromfile(f,'<f4',4*n).reshape(n,4)
    def samples(name):
        return np.memmap(path/(name+'.raw'),mode='r',dtype='<f4').reshape(721,-1,3)
    contact,control=samples('belt'),samples('control')
    levels=np.fromfile(path/'levels.bin','u1')
    assert levels.shape==(n,) and levels.min()>=9 and levels.max()<=15
    print(path.name)
    x,y,z=body[:,:3].T
    radius=np.hypot(x,y)
    belt=(abs(z)<1.6)&(radius<18)
    # Compare the same material points in each run, in the initial pose.
    delta=(control[90,:n,:2]-contact[90,:n,:2])*10
    for name,side in [('front',x>abs(y)*.6),('back',-x>abs(y)*.6)]:
        use=belt&side
        depth=(delta[use]*body[use,:2]).sum(1)/radius[use]
        print(name,'vertices',use.sum(),'mean level and indentation mm',
              round(levels[use].mean(),2),round(depth.mean(),3))
    if contact.shape[1]-n==1792:
        sleeve=contact[:,n+320:-160].reshape(721,41,32,3)
        # Turn angles of longitudinal edges up to 9 cm each side of ring 21.
        for i in (90,540,630):
            edge=np.diff(sleeve[i,11:32].astype(float),axis=0)
            unit=edge/np.linalg.norm(edge,axis=2,keepdims=True)
            angle=np.degrees(np.arccos(np.clip((unit[1:]*unit[:-1]).sum(2),-1,1)))
            print(i,'turn angles deg (median, p95, max)',np.round(np.percentile(angle,[50,95,100]),2))
