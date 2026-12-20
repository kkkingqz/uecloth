"""Re-sample the return and release on the two bodies that crossed Reserve."""
from pathlib import Path
import sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from slide import Sample, body_inputs, advance, save, np
from cycle import peak
from measure import Measure


def run(b,args):
    x,f,ins,room,m=body_inputs(b,*args)
    rows=[]
    for zone in ('belt','overlap'):
        for limit,guard in ((4,0),(8,0),(4,1),(8,1)):
            prev=None
            pos=40
            held=limit
            group=[]
            states=[]
            path=[(k,1.) for k in range(40,-1,-1)]+[(0,k/10) for k in range(9,-1,-1)]
            for target,load in path:
                held=advance(pos,held,target,load,limit)
                pos=target
                p=Sample(x,f,room,m,zone,pos-held)
                if guard and held:
                    p.limit_after_transport(x,ins,held)
                d,accepted,gain=p.shape(15*load,held)
                stats,y=Measure(x,f,p,None,'moving').row(15*load,d,ins)
                group.append(dict(body=b,zone=zone,limit_mm=limit,guard=guard,target_mm=target,
                                  load=load,drag_mm=held,step_mm=peak(y-prev) if prev is not None else 0.,
                                  accepted_mm=accepted,gain_mm=gain,**stats))
                states.append(y)
                prev=y
            for row,count in zip(group,ins.pairs(x,f,states),strict=True):
                row.update(new_self=count[2],reserve_pairs=count[3])
            rows+=group
            print(b,zone,limit,guard,max(row['reserve_pairs'] for row in group),flush=True)
    return rows


if __name__=='__main__':
    dest,*args=map(Path,sys.argv[1:])
    with ProcessPoolExecutor(max_workers=2) as pool:
        rows=[item for group in pool.map(run,'BT',[args]*2) for item in group]
    save(dest,rows)
