"""Cross an actual material vertex with the edge of the free band."""
from slide import Sample, DEPTH, np, length, body_inputs, Path, sys, save


def crossing(m,zone):
    # Outer boundary of the returning field. Front returns to both sides.
    if zone=='cuff':
        center=m.s-58
        valid=m.cuff>.99
    elif zone=='front':
        center=m.h+80
        valid=(m.g>.99)&(abs(abs(m.angle)-93)<12)
    else:
        center=m.z-120
        valid=(m.g>.99)&(abs(m.angle)>120)
    candidates=np.flatnonzero(valid&(center>1)&(center<39))
    i=candidates[np.argmin(abs(center[candidates]-20))]
    return i,center[i]


def edge(body,x,f,room,m):
    rows=[]
    for zone,depth in DEPTH.items():
        i,c=crossing(m,zone)
        for eps in (.1,.01,.001):
            for taper in (False,True):
                ys=[]
                for t in (c-eps,c+eps):
                    p=Sample(x,f,room,m,zone,t,taper)
                    y=x.copy()
                    y[p.ids]+=p.shape(depth,0)[0]
                    ys.append(y)
                step=length(ys[1]-ys[0])
                rows.append(dict(body=body,zone=zone,vertex=i,offset_mm=c,taper=int(taper),step_mm=2*eps,
                                 vertex_delta_mm=step[i],max_delta_mm=step.max()))
    return rows


if __name__=='__main__':
    dest,*args=map(Path,sys.argv[1:])
    rows=[]
    for b in 'SBT':
        x,f,_,room,m=body_inputs(b,*args)
        rows+=edge(b,x,f,room,m)
        print(b,flush=True)
    save(dest/'edges.csv',rows)
