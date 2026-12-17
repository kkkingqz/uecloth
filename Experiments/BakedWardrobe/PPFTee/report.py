"""Summarize only computed frames. Never count unobserved motion as clean."""
from pathlib import Path
import csv
import sys
import re
import numpy as np
from model import Model, table, norm

def read(file):
    with file.open() as f:
        return list(csv.DictReader(f))

def peak(rows,key):
    return round(max(float(r[key]) for r in rows),7)

def count(rows,key):
    return sum(float(r[key])>0 for r in rows)


def report(p,a,z,v):
    dst=v/'summary'
    dst.mkdir(exist_ok=True)
    starts=[]
    sessions=[]
    comparisons=[]
    checkpoints=[]
    regions=[]
    for k in 'BST':
        m=Model(p,a,k)
        base=z/'filtered'/k
        prior=[r for r in read(base/'frames.csv') if r['clip']=='arms_up']
        assert len(prior)==181
        pose=np.load(p/k/'arms_up.npz')['transform_cm'][90]
        skin=m.skin(pose)
        ref=np.load(base/'peaks.npz')['arms_up'].astype(float)
        def examine(name,frame,shirt):
            g=m.g
            ratio=(g.stretch(shirt)/g.scale).max(1)
            centers=g.form[g.tri].mean(1)
            high=ratio>1
            lateral=(abs(centers[:,0])>=14)&(centers[:,2]>=35)
            regions.append(dict(body=k,case=name,frame=frame,over=int(high.sum()),
                                lateral=int((high&lateral).sum()),other=int((high&~lateral).sum()),
                                ratio95=round(np.percentile(ratio,95),6),ratio_max=round(ratio.max(),6),
                                worst_face=int(ratio.argmax())))
        examine('P1.2',90,ref)
        for name in ('start','direct','relaxed'):
            starts.extend(read(v/k/f'{name}.csv'))
        for case in ('direct','relaxed','limit','fine','open','slide','stiff'):
            folder=v/case/k
            if not folder.exists():
                continue
            record=dict(body=k,case=case,status='',seconds='',steps=0,output_frames=0,last_time='',max_angle='',
                        principal_max='',principal_over='',max_ratio='',over_steps='',body_mm='',
                        hit_steps='',self_steps='',target_hit_steps='',blender_error_mm='',unwrapped='',
                        blender_hits='',blender_folds='',cause='')
            if not (folder/'status').exists():
                err=re.search(r'(\d+) element pairs too close',(folder/'export.log').read_text())
                assert err,folder
                record.update(status='preflight',cause=err.group())
                sessions.append(record)
                continue
            code,seconds=map(int,(folder/'status').read_text().split())
            log=(folder/'solver.log').read_text()
            assert 'cuda: device 0' in log
            rows=read(folder/'detail.csv')
            check=read(folder/'blender.csv')
            vid=[r for r in rows if r['stream']=='video']
            accepted=[r for r in rows if r['stream']=='accepted']
            assert len(check)==len(vid)
            record.update(status=code,seconds=seconds,steps=len(accepted),output_frames=len(vid)-1,
                          blender_error_mm=peak(check,'coordinate_error_mm'),
                          unwrapped=len(check)-count(check,'wrapped'),blender_hits=count(check,'hits'),
                          blender_folds=count(check,'folds'))
            if accepted:
                record.update(last_time=accepted[-1]['time'],max_angle=peak(accepted,'angle'),
                              principal_max=peak(accepted,'sigma'),principal_over=count(accepted,'principal_over'),
                              max_ratio=peak(accepted,'ratio'),over_steps=count(accepted,'over'),
                              body_mm=peak(accepted,'body_error_mm'),hit_steps=count(accepted,'hits'),
                              self_steps=count(accepted,'folds'),target_hit_steps=count(accepted,'target_hits'))
            if not code:
                assert len(vid)==(46 if case in ('relaxed','direct') else 211)
                record['cause']='completed'
            elif (folder/'stopped.txt').exists():
                record['cause']='stopped for slow progress'
            elif code==124:
                record['cause']='timeout'
            elif 'not positive definite' in log:
                record['cause']='nonfinite block Jacobi'
            elif 'contact starts overlapping' in log:
                record['cause']='contact offset'
            else:
                record['cause']='solver stop'
            sessions.append(record)
            for idx in sorted(set([0,30,45,72,90,120,210,len(vid)-1])):
                if idx<len(vid):
                    checkpoints.append(dict(body=k,case=case,**{f:q for f,q in vid[idx].items() if f!='stream'}))
            if len(vid)<31 or case in ('relaxed','direct'):
                continue
            pts=np.load(folder/'blender_tee.npz')['positions_cm'].astype(float)
            if len(vid)==211:
                examine(case,90,pts[120])
            for label,seq in [('P1.2',prior[:len(vid)-30]),('PPF',vid[30:])]:
                if label=='P1.2':
                    cuff,side,hem=m.shifts(pose,skin,ref) if len(seq)>90 else ('','','')
                    over=sum(float(r['ratio'])>1 for r in seq)
                    drift=0
                else:
                    cuff,side,hem=m.shifts(pose,skin,pts[120]) if len(seq)>90 else ('','','')
                    over=count(seq,'over')
                    drift=round(np.percentile(norm(pts[-1]-pts[30])*10,95),3)
                comparisons.append(dict(body=k,case=case,source=label,frames=len(seq),complete=int(len(seq)==181),
                                        max_ratio=peak(seq,'ratio'),over=over,max_faces=int(peak(seq,'faces')),
                                        shear95=peak(seq,'shear95'),hits=count(seq,'hits'),folds=count(seq,'folds'),
                                        cuff_mm=round(cuff,3) if cuff!='' else '',side_mm=round(side,3) if side!='' else '',
                                        hem_mm=round(hem,3) if hem!='' else '',return95_mm=drift if len(seq)==181 else ''))
    for name,rows in [('regions',regions),('start',starts),('runs',sessions),('comparison',comparisons),('frames',checkpoints)]:
        table(dst/(name+'.csv'),rows)

if __name__=='__main__':
    report(*map(Path,sys.argv[1:]))
