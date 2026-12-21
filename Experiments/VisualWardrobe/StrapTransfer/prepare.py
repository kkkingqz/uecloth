"""Use a single stance and the uninterrupted V09.6.3 movement without replaying cloth."""
import sys
from pathlib import Path
import numpy as np
from package_io import Package
from sequence import route,save,write_pack
from StrapTransfer.load_case import mask,Pull

def setup(cache,out,mode):
    p=Package(cache)
    seq,reads,version=route(p)
    save(out/'tracks.csv',reads)
    whole=np.concatenate(list(seq.values()))
    stand=np.tile(np.eye(3,4,dtype='f'),(187,whole.shape[1],1,1))
    clips=dict(rest=stand,pull=stand)
    if mode=='standard':
        clips.update(relay=stand)
    write_pack(cache,out,{**seq,'whole':whole,**clips},version)
    lines=[('continue' if i else 'reset')+' '+key+'\n' for i,key in enumerate(seq)]
    (out/'main/motion/joined.txt').write_text(''.join(lines))
    np.save(out/'joined.npy',whole)
    plan=[]
    for uid in ['W21','W09_W21']:
        g,v=p.open(uid)[1][-1]
        pin,w=mask(g,v,mode)
        path=out/'room'/uid/'support.bin'
        data=bytearray(path.read_bytes())
        _,total,_,_=np.frombuffer(data,'i',4)
        n=len(pin)
        assert np.array_equal(np.frombuffer(data,'u1',n,16),v['pin'])
        np.frombuffer(data,'u1',n,16)[:]=pin
        np.frombuffer(data,'f',n,16+total)[:]=w
        path.write_bytes(data)
        for key,y in {**clips,'joined':whole}.items():
            if mode=='confirm' and key!='joined':
                continue
            if mode=='guard' and (key!='joined' or uid!='W09_W21'):
                continue
            Pull(p,uid,key,mode)
            plan.append(f'{uid}_{key} {uid} {key} full all base {len(y)} 4 4 1 1 0 3 0 999\n')
    (out/'main/plan.txt').write_text(''.join(plan))

if __name__=='__main__':
    setup(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
