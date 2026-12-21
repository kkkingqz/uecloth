"""Exercise the W09-only cache path without a second UE client, in an empty directory."""
from pathlib import Path
import sys
import numpy as np
from wardrobe import Session,sha
from library import original,working,line,dimensions,SETTLE
from audit_session import clip,maxdist

def check(root,catalog):
    root.mkdir()
    (root/'catalog').symlink_to(catalog)
    session=Session(root)
    uid='W44_B_inner'
    rows=original(uid)
    rows['W09_front'][1][8]=.5
    body=''.join(line([k,code,*v,*working(code)]) for k,(code,v) in rows.items())
    def run(i,wanted):
        job=root/str(i)
        job.mkdir()
        (job/'request').write_text(f'{uid}|equip|{wanted}\n'+body)
        session.request(job,None)
        action,path=(job/'ready').read_text().split('|')
        file=Path(path)/'display.bin'
        assert sha(file)==(job/'version').read_text()
        return action,file
    action,file=run(1,'')
    assert action=='done'
    action,hit=run(2,sha(file))
    assert action=='hit' and hit.samefile(file)
    x,y=[clip(p,uid)[SETTLE:] for p in (catalog/uid/'room'/uid/'sf7.bin',file)]
    nb=dimensions(uid)[0]
    assert np.isfinite(y).all()
    delta=[maxdist(x[:,s],y[:,s]) for s in (slice(None,nb),slice(nb,None))]
    assert min(delta)>0
    print('frames',len(y),'peak body and W09 mm',*delta)

if __name__=='__main__':
    check(*[Path(a).resolve() for a in sys.argv[1:]])
