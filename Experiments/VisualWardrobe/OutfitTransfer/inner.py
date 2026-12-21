"""Counterfactual W09 contact on the same poses, changing one surface at a time."""
import sys
from pathlib import Path
import numpy as np
from costs import read,save
from DressedMotion.audit import contacts,KEYS,peak
from package_io import Package


def compare(folder):
    p=Package(folder/'fit/package')
    out=folder/'live'
    empty=np.empty((0,3),'i')
    faces=p.get('body')['faces']
    top=p.get('item_W09')['f']
    n=len(p.get('item_W09')['mass'])
    def take(name):
        path=out/(name+'_fast0')
        x,y,g=[np.load(path/(k+'.npy'),mmap_mode='r') for k in ('skin','shown','guide')]
        rows=[r for r in read(path/'geometry.csv') if r['stage']=='display']
        assert len(rows)==390
        return x,y[:,-n:],g[:,-n:],rows
    x,a,g,r=take('W09')
    result=[]
    for uid in ('W09_W21','W09_W44'):
        z,b,h,s=take(uid)
        hits=[i for i in range(36,390) if int(r[i]['body_outer']) or int(s[i]['body_top'])]
        ids=sorted(set(hits+[35,89,143,197,239,251,256,269,299,300,389]))
        for lo in range(0,len(ids),12):
            part=ids[lo:lo+12]
            def pairs(skin):
                return contacts(folder/'measure.so',faces,top,empty,empty,n,0,
                                skin[part],[a[part],b[part]])[:,:,KEYS.index('body_outer')]
            solo,stack=pairs(x),pairs(z)
            for j,i in enumerate(part):
                assert solo[j,0]==int(r[i]['body_outer']) and stack[j,1]==int(s[i]['body_top'])
                result.append(dict(body=p.body,uid=uid,tick=i,incident=int(i in hits),
                    solo=solo[j,0],swap_top=solo[j,1],swap_skin=stack[j,0],set=stack[j,1],
                    skin_mm=peak((x[i]-z[i])*1000),inner_mm=peak((a[i]-b[i])*1000),
                    solo_guide_mm=peak((a[i]-g[i])*1000),inner_guide_mm=peak((b[i]-h[i])*1000)))
    save(folder/'inner.csv',result)


if __name__=='__main__':
    compare(Path(sys.argv[1]))
