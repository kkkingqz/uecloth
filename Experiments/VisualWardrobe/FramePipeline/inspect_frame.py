"""Read back the UE submission and test the mixer independently in double precision."""
from pipeline import cases, Path, view, model, np, sys, Pad, Output, wp, blend, smooth, save
from cases import N, MOTION, SETTLE, SWITCH
from measure_boundary import take, strain
from area import sample
from concurrent.futures import ProcessPoolExecutor
import time
import csv


def peak(v):
    return float(np.linalg.norm(v,axis=-1).max())


class Record:
    def __init__(self,out,ax,case):
        name,uid,clip,preset=case
        self.name=name
        self.clip=clip
        self.s=model(ax,uid[:5])
        n,nb=len(self.s.m.guide),len(self.s.m.rest)
        main=out/'main'
        path=main/'input'/uid
        self.trace,self.z=take(main,name,n)
        count=N[MOTION[uid[:3]]]
        self.data=view(out/'room',uid,clip,n,nb)[:count]
        self.x=self.data[:,:nb]
        self.g=self.data[:,nb:]
        self.mixed=np.load(main/(name+'.npy'),mmap_mode='r')
        self.raw=np.fromfile(main/(name+'.solver'),'<f4').reshape(count,n,3)
        self.pad=Pad(self.x[0],self.s.m.f) if name.endswith('_pad') else None
        weights=(out/'room'/uid/'support.bin').read_bytes()
        self.pin=np.frombuffer(weights,'u1',n,16).astype(bool)
        self.w=np.frombuffer(weights,'f',n,16+n).astype(float)[:,None]
        with (path/'all.body').open('rb') as f:
            self.ids=np.fromfile(f,'i',np.fromfile(f,'i',1)[0])
        e=self.s.tr.g['edges']
        self.seam=e[self.pin[e[:,0]]!=self.pin[e[:,1]]]
        self.border=np.unique(self.seam)
        t=self.trace
        assert self.raw.shape==self.mixed.shape==self.z.shape
        assert (t['step']==np.arange(count)).all() and t['restart'].sum()==t['restart'][0]==1
        assert (t['dynamic']==(~self.pin).sum()).all() and (t['proxy']==len(self.ids)).all()
        assert (t['it'][1:]==4).all() and (t['sub'][1:]==4).all()
        assert max(t['pin_mm'].max(),t['proxy_mm'].max())==0.
        assert (t['gpu_ms']>0).any()
        for v in (self.raw,self.mixed):
            np.testing.assert_array_equal(v[:,self.pin],self.g[:,self.pin])

    def env(self,j):
        return self.pad.apply(self.x[j]) if self.pad else self.x[j]

    def mix(self,j,adaptive):
        g=self.g[j].astype(float)*1000
        delta=self.raw[j].astype(float)*1000-g
        alpha=self.w
        q=smooth((np.linalg.norm(delta,axis=1,keepdims=True)-4)/14)
        return g+delta*(alpha+adaptive*alpha*(1-alpha)*q)


def geometry(args):
    out,ax,case=args
    rec=Record(out,ax,case)
    m=rec.s.m
    name=rec.name
    edges=rec.seam
    def spans(p):
        return np.linalg.norm(p[edges[:,1]]-p[edges[:,0]],axis=1)
    rows=[]
    anchors=rec.s.tr.pin
    if rec.pad:
        baseline=take(out/'main','W44_S_move',len(m.guide))[1]
    for j in range(SETTLE,len(rec.z)):
        i=j-SETTLE
        a=blend(name[:3],i) if name.endswith('_switch') else 1000
        raw=rec.raw[j].astype(float)*1000
        y=rec.mixed[j].astype(float)*1000
        z=rec.z[j].astype(float)*1000
        mix_mm=peak(rec.mix(j,a/1000)-y)
        assert mix_mm<.001,(name,j,mix_mm)
        x=rec.x[j].astype(float)*1000
        g=rec.g[j].astype(float)*1000
        shift=g-rec.g[j-1].astype(float)*1000
        c=rec.env(j).astype(float)*1000
        late_proxy=peak(c[rec.ids]-rec.env(j-1)[rec.ids].astype(float)*1000)
        late_pin=peak(shift[rec.pin])
        repeat=peak((y+shift-rec.mix(j,a/1000))[~rec.pin])
        hits=m.geo.pairs(x,[raw,y,z])
        layer=[0,0,0]
        if rec.pad:
            layer=m.geo.pairs(c,[baseline[j].astype(float)*1000,y,z])[:,0]
        ratio=(strain(rec.s.tr.g,z)/m.envelope).max()
        area=100*(1-sample(rec.s.tr.g,z)[0]/sample(rec.s.tr.g,y)[0])
        rows.append(dict(case=name,frame=i,adaptive=a,mix_mm=mix_mm,late_proxy_mm=late_proxy,
            late_pin_mm=late_pin,double_mm=repeat,late_display_mm=peak(z-rec.z[j-1].astype(float)*1000),
            raw_body=hits[0,0],raw_self=hits[0,1],mixed_body=hits[1,0],mixed_self=hits[1,1],
            body=hits[2,0],self=hits[2,1],limit=ratio,area_loss_pct=area,
            layer_ignore=layer[0],layer_mixed=layer[1],layer_display=layer[2],
            seam_edges=len(edges),seam_mm=spans(z).max(),
            seam_change_mm=np.abs(spans(z)-spans(rec.z[j-1].astype(float)*1000)).max(),
            anchor_offset_mm=peak((z-g)[anchors]),support_offset_mm=peak((z-g)[rec.pin]),
            free_offset_mm=peak((z-raw)[~rec.pin])))
    print('geometry',name,len(rows),flush=True)
    model.cache_clear()
    return rows


def verify_log(out):
    log=(out/'main/run.log').read_text()
    assert 'hardware=1 timestamps=1 solver=CPU' in log and f'V07_COMPLETE {len(list(cases(out)))}' in log
    assert all(log.count('V07_END '+k[0]+'\n')==1 for k in cases(out))
    for name,uid,_,preset in cases(out):
        part=log.split('V07_START '+name+' ')[1].split('V07_END '+name)[0]
        friction=[line.split('V08_FRICTION ')[1] for line in part.splitlines() if 'V08_FRICTION ' in line]
        assert friction==(['skin=0.35 self=0.35','skin=0.00 self=0.35','skin=0.35 self=0.35'] if preset=='drop' else [])


def follow(out,ax):
    # A single reader can start once the first trace is closed. No CUDA context.
    rows=[]
    for case in cases(out):
        for _ in range(360):
            if 'V07_END '+case[0]+'\n' in (out/'main/run.log').read_text():
                break
            if 'Traceback' in (out/'worker.log').read_text():
                raise RuntimeError('worker stopped')
            time.sleep(1)
        rows.extend(geometry((out,ax,case)))
    save(out/'geometry.csv',rows)


def replay(out,ax,h,c5):
    wp.set_device('cuda:0')
    rows=[]
    changes=[]
    layers=[]
    with (out/'worker.csv').open() as f:
        timings=iter(list(csv.DictReader(f)))
    for case in cases(out):
        r=Record(out,ax,case)
        name=r.name
        display=Output(r.s,r.env(0),r.g[0],ax,h,c5)
        for j,shown in enumerate(r.z):
            i=max(j-SETTLE,0) if r.clip=='move' else 0
            y=r.mixed[j]
            x,g=r.env(j),r.g[j]
            row=next(timings)
            a=blend(name[:3],i) if name.endswith('_switch') else 1000
            assert (row['case'],int(row['tick']),int(row['frame']),int(row['adaptive']))==(name,j,i,a)
            z=display.apply(x,g,y,i)[0]
            rows.append(dict(case=name,tick=j,replay_mm=peak(z-shown)*1000,worker_ms=row['worker_ms'],
                             gpu_ms=row['gpu_ms']))
            if r.pad and j>=SETTLE:
                plain=display.apply(r.x[j],g,y,i)[0]
                hit=r.s.m.geo.pairs(x.astype(float)*1000,[plain.astype(float)*1000,shown.astype(float)*1000])
                layers.append(dict(frame=i,proxy_points=np.intersect1d(r.ids,r.pad.ids).size,
                    layer_points=len(r.pad.ids),chaos_only_pairs=hit[0,0],both_pairs=hit[1,0],
                    delta_mm=peak(shown-plain)*1000))
            if name.endswith('_switch') and i:
                start,end=SWITCH[name[:3]]
                if not (start<i<=start+8 or end<i<=end+8):
                    continue
                # Keep this exact state. Vary only the visual mode, without advancing Chaos.
                def result(strength):
                    v=(r.mix(j,strength)*.001).astype('f')
                    return display.apply(x,g,v,i)[0][r.border].astype(float)*1000
                ramp=peak(result(a/1000)-result(blend(name[:3],i-1)/1000))
                abrupt=peak(result(1.)-result(0.))
                changes.append(dict(case=name,frame=i,adaptive=a,ramp_mm=ramp,abrupt_mm=abrupt))
        print(name,max(r['replay_mm'] for r in rows),flush=True)
    assert next(timings,None) is None
    save(out/'replay.csv',rows)
    if changes:
        save(out/'switch.csv',changes)
    if layers:
        save(out/'layers.csv',layers)
    assert max(r['replay_mm'] for r in rows)<.001


if __name__=='__main__':
    out,ax,h,c5=map(Path,sys.argv[1:5])
    if sys.argv[5:]==['follow']:
        follow(out,ax)
    else:
        verify_log(out)
        if sys.argv[5:]==['replay']:
            replay(out,ax,h,c5)
        else:
            with ProcessPoolExecutor(max_workers=4) as pool:
                save(out/'geometry.csv',[r for block in pool.map(geometry,[(out,ax,c) for c in cases(out)]) for r in block])
