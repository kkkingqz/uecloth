"""One row per cut and figure. The two support experiments do not count as free retention."""
from pathlib import Path
import sys,csv,numpy as np
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import table
def read(d,name):return list(csv.DictReader((d/(name+'.csv')).open()))
def select(a,**fields):return [r for r in a if all(r[k]==str(v) for k,v in fields.items())]
def data(a,k):return np.array([float(r[k]) for r in a])
def med(a,k):return np.median(data(a,k))
def summary(d):
    results=[]
    for source,kind in [('.','free'),('pinned','kinematic'),('supported','post')]:
        folder=d/source
        if not (folder/'runs.csv').exists():continue
        runs,phases,mat,edges=[read(folder,n) for n in ['runs','phases','material','border']]
        for key in dict.fromkeys(r['key'] for r in runs):
            a=select(runs,key=key)
            e=select(edges,key=key)
            tag=dict(mode=kind,key=key,figure=key[-1],style=a[0]['style'],waist=a[0]['waist'])
            assert len(a)==len(e)==3
            row=dict(**tag,below_hip=sum(data(a,'below_hip_end')),below_knee=sum(data(a,'below_knee_end')))
            for group,fields in [(a,'slip_rest_mm slip_end_mm waist_rest_mm waist_end_mm hem_drop_mm hem_speed95_mm_s'),
                    (e,'top_rest_cm top_end_cm top_over_frames max_edge_rest_cm max_edge_cm first_over_frames'),
                    (select(phases,key=key,phase='common'),'hits peak_mm waist_hits hip_hits lower_hits lower_peak_mm lower_self self_frames skin_added flips inward_ml outward_ml')]:
                for f in fields.split():row[f]=med(group,f)
            for phase,f in [('walk',375),('wide',675),('side',915),('lift',1074)]:
                group=select(phases,key=key,phase=phase)
                assert len(group)==3
                for k in ('lower_hits','lower_peak_mm','both_legs','below_hip','hem_span_z_mm'):
                    row[phase+'_'+k]=med(group,k)
                for k in ('over_pct','lower_over_pct','waist_over_pct','fold90'):
                    row[phase+'_'+k]=med(select(mat,key=key,frame=f),k)
            results.append(row)
        for style in ['narrow','flare']:
            def filt(rows):return [r for r in rows if r['key'].startswith(style+'70_')]
            a=filt(runs)
            print(kind,style,len(a),'hip / knee',sum(data(a,'below_hip_end')),sum(data(a,'below_knee_end')))
            def describe(group,fields):
                print(' '.join(k+'='+str(round(med(group,k),3)) for k in fields.split()))
            describe(a,'slip_rest_mm slip_end_mm waist_rest_mm waist_end_mm hem_speed95_mm_s')
            describe(filt(edges),'max_edge_rest_cm max_edge_cm first_over_frames')
            describe(select(filt(phases),phase='common'),'hits peak_mm waist_hits hip_hits lower_hits lower_peak_mm self_frames lower_self skin_added flips inward_ml outward_ml')
            if kind!='kinematic':continue
            for phase,f in [('walk',375),('wide',675),('side',915),('lift',1074)]:
                print(phase)
                describe(select(filt(phases),phase=phase),'hits lower_hits lower_peak_mm both_legs hem_span_z_mm knee_gap_cm foot_gap_y_cm')
                describe(select(filt(mat),frame=f),'waist_over_pct lower_over_pct over_pct fold90')
        if kind=='kinematic':
            pairs=[]
            for phase,f in [('walk',375),('wide',675),('side',915),('lift',1074)]:
                for k in 'ABMNOS':
                    for i in range(1,4):
                        diff=dict(phase=phase,frame=f,figure=k,rep=i)
                        for group,fields in [(select(phases,phase=phase),'lower_hits lower_peak_mm lower_self waist_hits'),
                                             (select(mat,frame=f),'lower_over_pct waist_over_pct')]:
                            narrow,flare=[select(group,rep=i,key=cut+'70_'+k)[0] for cut in ('narrow','flare')]
                            for field in fields.split():diff[field]=float(flare[field])-float(narrow[field])
                        pairs.append(diff)
                sample=select(pairs,phase=phase)
                print('flare lower / equal / higher',phase)
                for k in ('lower_hits','lower_peak_mm','lower_self','waist_hits','lower_over_pct'):
                    v=data(sample,k)
                    print(k,(v<0).sum(),(v==0).sum(),(v>0).sum())
            table(d/'paired.csv',pairs)
    table(d/'overview.csv',results)
    if (d/'solo/runs.csv').exists():
        a=read(d/'solo','runs')
        for k in 'init_ms prep_ms skin_ms chaos_ms p50_ms p95_ms p99_ms'.split():print(k,data(a,k),med(a,k))
if __name__=='__main__':summary(Path(sys.argv[1]))
