from records import *
doc=Path(sys.argv[1])
def rows(n,**kw):
    return [r for r in csv.DictReader((doc/(n+'.csv')).open()) if all(r[k]==v for k,v in kw.items())]
def v(r,k):return np.array([float(i[k]) for i in r])
def p(r,*keys):return ' '.join(f'{np.median(v(r,k)):.3f}' for k in keys)
def spread(r,k):
    a=v(r,k)
    return tuple(float(round(x,4)) for x in (min(a),np.median(a),max(a)))
def n(r,*keys):return [int(sum(v(r,k)>0)) for k in keys]
fig='ABHNLOT'
for opt in ('32','34','sliding','openband'):
    pre='' if opt in ('32','34') else 'band/'
    print(opt)
    a=rows(pre+'runs',variant=opt)
    print('runs unique',len(set(r['sha256'] for r in a)),p(a,'prep_ms','skin_ms','p50_ms','p95_ms','p99_ms','before_release_mm','after300_mm','after2s_mm','recovery_ms'))
    if not pre:print('chaos/rest',p(a,'init_ms','chaos_ms','rest_speed95'),spread(a,'rest_speed95'))
    for z in ['chest.L','abdomen','arm.L','thigh.L']:
        r=rows(pre+'zones',variant=opt,zone=z)
        print(z,p(r,'shift_load','free_mm','dynamic_mm','reduction_pct','total_excursion_mm','settle_ms','speed95_mm_s'),sum(v(r,'total_settle_ms')<0))
    for ph in ('all','rest','slow','fast','lean','turn','leg','shift','end'):
        r=rows(pre+'phases',phase=ph,variant=opt)
        print(ph,n(r,'hits','cloth_self','skin_self','flips'),p(r,'hits','area_cm2','pierce_mm','indent_mm','inward_ml','outward_ml','loss_ml'),round(max(v(r,'pierce_mm')),3))
a=rows('runs')
print('total',p(a,'prep_ms','init_ms','skin_ms','chaos_ms','p50_ms','p95_ms','p99_ms'),max(v(a,'kinematic_error_mm')),max(v(a,'after2s_mm')))
for z in ['chest.L','abdomen','arm.L']:
    for f in fig:
        a,b=[rows('zones',variant=size,figure=f,zone=z) for size in ['32','34']]
        print(f,z,p(a,'shift_load','dynamic_mm','settle_ms'),p(b,'shift_load','dynamic_mm','settle_ms'),round(np.ptp(v(a,'dynamic_mm')),3),round(np.ptp(v(b,'dynamic_mm')),3))
for ph in ('all','rest','slow','fast','lean','turn','leg','shift','end'):
    r=rows('phases',phase=ph)
    print(ph,n(r,'hits','cloth_self','skin_self','flips'),p(r,'hits','area_cm2','pierce_mm','indent_mm','inward_ml','outward_ml','loss_ml'),spread(r,'longest'))
from collections import Counter
r=rows('excursions')
print('sites',Counter(i['bone'] for i in r))
for opt in ('32','34'):
    r=rows('excursions',variant=opt)
    print(opt,p(r,'peak_mm','hem_up_mm','hem_down_mm','cuff_up_mm','cuff_end_mm'))
    for z in ('chest.L','abdomen','arm.L','thigh.L'):
        a=rows('replay',variant=opt,zone=z)
        print(z,p(a,'free_mm','replay_mm','linked_mm'),sum(v(a,'replay_settle_ms')<0),sum(v(a,'linked_settle_ms')<0))
for frame in [300,390,558,720,840,990,1104,1116,1140,1260]:
    r=rows('material',frame=str(frame))
    print(frame,n(r,'pairs','self_pairs','over_pct','fold90'),p(r,'hem_mm','cuff_mm','over_pct','weft95','warp95','shear95','fold90'),
          *[p(rows('edges',frame=str(frame),side=j),'rise_mm','outward_ml') for j in ['below','above']])
print('material samples',len(rows('material')))
for frame in ['1104','1116','1139','1140','1157']:
    print(frame,[np.round(v(rows('band/edges',frame=frame,side=sd),'outward_ml').sum()/7,3) for sd in ['lower','upper']])
for z in ('chest','abdomen','arm.L','thigh.L'):
    print(z,[(i,p(rows('band/edges',frame=str(i),side='lower',zone=z),'outward_ml','centre_mm'),p(rows('band/edges',frame=str(i),side='upper',zone=z),'outward_ml','centre_mm')) for i in [1104,1139]])
