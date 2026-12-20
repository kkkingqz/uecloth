"""Forward and reverse tests. The sequence is geometric, without a frame clock."""
from concurrent.futures import ProcessPoolExecutor
from slide import DEPTH, Sample, advance, body_inputs, length, dot, np, sys, Path, save, volume
from measure import Measure


def program(limit,step=4):
    seq=[('rest',0,0.)]+[('load',0,i/5) for i in range(1,6)]
    seq+=[('out',v,1.) for v in range(step,41,step)]
    seq+=[('hold',40,1.)]*2
    seq+=[('back',v,1.) for v in range(40-step,-1,-step)]
    seq+=[('stop',0,1.)]*2+[('release',0,i/5) for i in range(4,-1,-1)]
    seq+=[('reset',0,0.)]
    pos=drag=0.
    for phase,target,load in seq:
        drag=advance(pos,drag,target,load,limit)
        pos=target
        yield phase,target,load,drag


def peak(d):
    return float(np.sqrt(dot(d,d).max()))


def test_zone(body,zone,x,f,ins,room,m):
    depth=DEPTH[zone]
    # Cache only identical material state and command. Each unique state
    # still has its own surface measurements and whole-mesh pair test.
    cache={}
    metrics={}
    index={}
    for limit,guard in [(0,0),(4,0),(8,0),(4,1),(8,1)]:
        for phase,target,load,drag in program(limit):
            key=(target,load,drag,guard if drag else 0)
            if key in cache:
                continue
            p=Sample(x,f,room,m,zone,target-drag)
            if key[3]:
                p.limit_after_transport(x,ins,drag)
            d,accepted,gain=p.shape(load*depth,drag)
            # No fixed-height girth measurement on a translating footprint.
            audit=Measure(x,f,p,None,'moving')
            stats,y=audit.row(depth*load,d,ins)
            axial=dot(d,p.travel)
            stats.update(accepted_mm=accepted,gain_mm=gain,axis_core_mm=np.median(axial[p.core]),
                         alignment_mm=abs(axial[p.core]-drag).max(),max_mm=peak(d))
            cache[key]=y
            metrics[key]=stats
            index[key]=p.ids[p.core]
    keys=list(cache)
    for i in range(0,len(keys),24):
        group=keys[i:i+24]
        for key,count in zip(group,ins.pairs(x,f,[cache[k] for k in group]),strict=True):
            metrics[key].update(zip(('original_self','self_pairs','new_self','reserve_pairs'),count,strict=True))
    rows=[]
    summary=[]
    for limit,guard in [(0,0),(4,0),(8,0),(4,1),(8,1)]:
        path=[]
        prev=x
        old_center=0.
        out={}
        fine={(phase,t):d for phase,t,load,d in program(limit,1)}
        for i,(phase,target,load,drag) in enumerate(program(limit)):
            assert drag==fine[phase,target] or phase in ('load','release')
            k=(target,load,drag,guard if drag else 0)
            y=cache[k]
            center=target-drag
            if phase=='out' or (phase=='load' and load==1):
                out[target]=y
            hyst=peak(y-out[target]) if phase=='back' else ''
            row=dict(body=body,zone=zone,limit_mm=limit,guard=guard,step=i,phase=phase,target_mm=target,
                     load=load,drag_mm=drag,center_mm=center,material_step_mm=center-old_center,
                     step_mm=peak(y-prev),history_mm=hyst,**metrics[k])
            path.append(row)
            old_center=center
            prev=y
        rows+=path
        at=lambda label:[a for a in path if a['phase']==label]
        mid=next(a for a in at('back') if a['target_mm']==20)
        first=index[0,1,0,0]
        final_key=(40,1,limit,guard)
        axial=dot(cache[final_key][first]-x[first],m.e if zone=='cuff' else m.vertical)
        end=index[final_key]
        item=dict(body=body,zone=zone,limit_mm=limit,guard=guard,states=len(path),
                  travel_mm=at('out')[-1]['center_mm'],first_core_axis_mm=np.median(axial),
                  core_retained=len(np.intersect1d(first,end))/len(first),
                  drag20_mm=mid['axis_core_mm'],history20_mm=mid['history_mm'],
                  peak_history_mm=max(a['history_mm'] for a in at('back')),
                  loaded_return_mm=at('back')[-1]['history_mm'],
                  hold_drift_mm=max(a['step_mm'] for a in at('hold')+at('stop')),
                  after_release_mm=at('release')[-1]['max_mm'],
                  movement_step_mm=max(a['step_mm'] for a in at('out')+at('back')),
                  release_step_mm=max(a['step_mm'] for a in at('release')),
                  min_gap_mm=min(a['min_gap_mm'] for a in path))
        for key in ('new_self','reserve_pairs','rotated90','over_limit_mm','balance_cc',
                    'bend_max_deg','edge_max','strain95_pct','alignment_mm','worst_unmet_mm'):
            item[key]=max(abs(a[key]) for a in path)
        summary.append(item)
    # Linear interpolation between static positions with no carry.
    mixes=[]
    ys=[]
    for spacing in (8,16,40):
        for t in range(0,41-spacing,spacing):
            c=t+spacing//2
            y=.5*(cache[t,1,0,0]+cache[t+spacing,1,0,0])
            area,_,_=m.at(zone,c)
            projected=dot(y-x,area.direction)
            loaded=area.load>0
            mixes.append(dict(body=body,zone=zone,spacing_mm=spacing,center_mm=c,
                              max_error_mm=peak(y-cache[c,1,0,0]),volume_cc=volume(y[f])-volume(x[f]),
                              under_load_out_mm=projected[loaded].max(initial=0.),
                              half_load_out_mm=projected[area.load>=.5].max(initial=0.),
                              over_limit_mm=(-projected-room).max(initial=0.)))
            ys.append(y)
    for row,count in zip(mixes,ins.pairs(x,f,ys),strict=True):
        row.update(new_self=count[2],reserve_pairs=count[3])
    return rows,summary,mixes


def run(body,args):
    data=body_inputs(body,*args)
    results=[[],[],[]]
    for zone in DEPTH:
        batch=test_zone(body,zone,*data)
        for store,part in zip(results,batch,strict=True):
            store.extend(part)
        print(body,zone,'done',flush=True)
    return results


if __name__=='__main__':
    dest,*args=map(Path,sys.argv[1:])
    with ProcessPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(run,'SBT',[args]*3))
    for i,k in enumerate(('states','cycles','mixes')):
        save(dest/(k+'.csv'),[row for group in results for row in group[i]])
