"""Short tables for V04.3. Keep all raw cases, including out-of-span projections."""
import csv
from pathlib import Path
import sys
from statistics import median
from collections import defaultdict


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(path,rows):
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def summary(rows):
    groups=defaultdict(list)
    for r in rows:
        if r['stage']=='corrected':
            groups[r['group'],r['mode'],r['method']].append(r)
    output=[]
    for (group,mode,method),data in groups.items():
        row=dict(group=group,mode=mode,method=method,n=len(data),
                 interpolated=sum(0<float(r['weight'])<1 for r in data),
                 mesh_clear=sum(r['contact']==r['self']=='0' for r in data))
        for key in ['surface','points','support_z','rim_z','armhole','shoulder','diagonal','belt','over_pct','peak']:
            d=[abs(float(r[key])) for r in data if r[key]!='']
            row['med_abs_'+key]=round(median(d),4) if d else ''
            row['max_abs_'+key]=round(max(d),4) if d else ''
        output.append(row)
    return output


def effects(rows):
    raw={(r['code'],r['body'],r['method']):r for r in rows
         if r['stage']=='raw' and r['mode']=='loose'}
    effects=defaultdict(list)
    for (code,b,method),r in raw.items():
        if not method.startswith('omit_'):
            continue
        base=raw[code,b,'all']
        delta={k:abs(float(r[k]))-abs(float(base[k])) for k in
               ('surface','support_z','rim_z','armhole','shoulder','diagonal','belt') if base[k]!=''}
        effects[code,method[5:]].append((b,delta))
    output=[]
    for (code,feature),data in effects.items():
        b,d=max(data,key=lambda v:abs(v[1]['surface']))
        row=dict(code=code,omitted=feature,n=len(data),worst_abs_body=b,change_mm=d['surface'],
                 worse_count=sum(x['surface']>0 for _,x in data))
        for k in ['surface','support_z','rim_z','armhole','shoulder','diagonal','belt']:
            vals=[x[k] for _,x in data if k in x]
            row['med_'+k]=round(median(vals),5) if vals else ''
            row['max_abs_'+k]=round(max(map(abs,vals)),5) if vals else ''
        output.append(row)
    return output


def main(root,dest):
    rows=read(root/'primary/comparison.csv')
    assert rows==read(root/'repeat/comparison.csv')
    direct=read(root/'direct.csv')
    assert len(direct)==22
    for r in rows:
        assert r['body'] not in r['library'].split('+')
        assert r['code']!='W49' or 'B' not in r['library'].split('+')
        assert -1e-6<=float(r['weight'])<=1.000001
        assert float(r['weight'])+float(r['third'])<=1.000001
    pairs={(r['code'],r['body']) for r in rows}
    assert len(pairs)==21 and ('W49','B') not in pairs
    write(dest/'methods.csv',summary(rows))
    write(dest/'ablation.csv',effects(rows))
    write(dest/'new.csv',[r for r in rows if r['group']=='new' and r['stage']=='corrected'])
    mapped={(r['code'],r['body'],r['method'],r['mode']):r for r in rows if r['stage']=='raw'}
    before=[]
    for r in rows:
        if r['stage']!='corrected' or r['method']!='all' or r['mode']!='loose':
            continue
        k=r['code'],r['body'],r['method'],r['mode']
        q=mapped[k]
        entry=dict(code=r['code'],body=r['body'],source1=r['a'],source2=r['b'],weight=r['weight'])
        for metric in ('surface','contact','self','armhole','diagonal','shoulder','support_z','rim_z','belt','over_pct'):
            entry[metric+'_before']=q[metric]
            entry[metric+'_after']=r[metric]
        before.append(entry)
    write(dest/'correction.csv',before)
    assert len(before)==21
    print('attempts',len(rows),'targets',len(pairs),'direct',len(direct))


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
