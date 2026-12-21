"""Response to changing a single parameter at step 12, then restoring it at 37."""
from pathlib import Path
import sys
import numpy as np
from review import Input,dist,rms,save,take


def run(room,out):
    result=[]
    stops=[]
    for batch in ('material','serial'):
        for key in ('W30','W44'):
            a=Input(room,key)
            def read(label):
                t,x=take(out/batch,key+'_'+label,a.n)
                assert np.array_equal(a.clips['rapid_squats'][:len(t),a.nb:][:,a.pin],x[:,a.pin])
                return t,x[:,~a.pin].astype(float)
            def delta(x,y):
                return rms(dist(x,y))
            t,b=read('original')
            _,repeat=read('duplicate')
            scatter=delta(b,repeat)
            for prop in ['warp','weft','bias','bend','damping','friction','thickness','density','rebuild']:
                ts,start=read(('density' if prop=='rebuild' else prop)+'_start')
                live,x=read('rebuild' if prop=='rebuild' else prop+'_live')
                change=delta(x,b)
                exact=int(np.array_equal(x[:12],b[:12]))
                movement=np.flatnonzero(change[12:37]>0)
                different=np.flatnonzero(delta(start,b)>0)
                match=''
                restore=''
                undo_effect=''
                if batch=='serial' and prop!='rebuild':
                    _,keep=read(prop+'_keep')
                    match=int(np.array_equal(x[:37],keep[:37]))
                    response=np.flatnonzero(delta(x,keep)[37:]>0)
                    undo_effect=delta(x,keep)[37]
                    if match and len(response):
                        restore=int(response[0])
                result.append(dict(batch=batch,item=key,parameter=prop,free=len(b[0]),prefix_equal=exact,
                    delay_frames=int(movement[0]) if exact and len(movement) else '',undo_prefix_equal=match,
                    undo_delay_frames=restore,first_start_diff=int(different[0]) if len(different) else '',
                    repeat_pre_mm=scatter[:12].max(),repeat_active_mm=scatter[12:37].max(),
                    pre_mm=change[:12].max(),step12_mm=change[12],undo_step37_mm=undo_effect,max_active_mm=change[12:37].max(),
                    from_start_mm=delta(start,b)[12:37].max(),live_vs_start_mm=delta(x,start)[12:37].max(),
                    end_mm=change[-1],jump_before_mm=dist(x[11],x[10]).max(),jump_mm=dist(x[12],x[11]).max(),
                    undo_jump_mm=dist(x[37],x[36]).max(),edit_ms=live['chaos_ms'][12],
                    resume_ms=live['chaos_ms'][37],restart=int(live['restart'][12]),
                    base_g=t['mass_kg'][11]*1000,live_g=live['mass_kg'][13]*1000,
                    initial_g=ts['mass_kg'][13]*1000,undo_g=live['mass_kg'][38]*1000))
            if batch=='serial':
                src=a.clips['rapid_squats'][:,a.nb:][:,a.pin]
                for label in ['stop','damped']:
                    _,x=read(label)
                    v=delta(x[1:],x[:-1])*60
                    for start in range(111,141,10):
                        stops.append(dict(item=key,mode=label,start=start,frames=10,
                            anchor_rms_mm_s=delta(src[start:start+10],src[start-1:start+9]).mean()*60,
                            free_rms_mm_s=v[start-1:start+9].mean(),last_mm_s=v[start+8]))
    save(out/'metrics/material_response.csv',result)
    save(out/'metrics/settle.csv',stops)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
