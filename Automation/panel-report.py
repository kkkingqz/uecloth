"""Compare changes in weight with changes in where it is applied."""
from pathlib import Path
import csv,json,runpy,subprocess,sys
import numpy as np
from shirt_zones import regions

root=Path(sys.argv[1]).resolve()
groups=sys.argv[2:] or ['Panels','Matched']
subprocess.run([sys.executable,Path(__file__).with_name('loaded-report.py'),root,*groups],check=True)
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
trace,table=audit['trace'],audit['table']
items={r['case']:r for r in csv.DictReader((root/'loaded.csv').open())}
paths={}
for group in groups:
    for link in sorted((root/group).glob('*.path')):
        base=Path(link.read_text().strip())
        assert link.with_suffix('.txt').read_bytes()==(base/'inputs.txt').read_bytes()
        for line in (base/'inputs.txt').read_text().splitlines():
            name=line.split()[0]
            assert name not in paths and '-TRPShoulder' not in line
            paths[name]=base/name
assert paths.keys()==items.keys()
summary=[]
history=[]
modes=['None','Sleeves','Bodice','Full']
if 'Matched' in groups:modes+=['EvenSleeves','EvenBodice']
for body in 'AC':
    names=[f'{mode}-{body}-100-sport' for mode in modes]
    assert len({items[n]['input_sha256'] for n in names})==1
    scales=[np.fromfile(paths[n]/'panel-gravity.bin','<f4') for n in names]
    np.testing.assert_array_equal(scales[0],np.zeros(5260))
    np.testing.assert_array_equal(scales[3],np.ones(5260))
    np.testing.assert_allclose(scales[1]+scales[2],scales[3],atol=1.e-7)
    weights=[json.loads((paths[n]/'panel-load.json').read_text()) for n in names]
    assert len({w['mass'] for w in weights})==1
    if 'Matched' in groups:
        for i in (1,2):
            assert np.ptp(scales[i+3])==0
            assert abs(weights[i+3]['loaded']-weights[i]['loaded'])<1.e-7
    for name,info in zip(names,weights):
        case=paths[name]
        result=items[name]
        last=int(result['last'])
        assert 90<=last<=390
        x=trace(case,'partial' if result['stop'] else 'belt')[:,13348:]
        raw=trace(case,'before-limit')[:,13348:]
        pin=json.loads((case/'fit.json').read_text())['support_ids']
        e,zones=regions(case)
        drop=10*(x[60,pin,2]-x[:,pin,2]).mean(1)
        points={}
        for t in sorted({60,70,80,90,last,*range(91,min(121,last+1)),*range(150,last+1,30)}):
            delta=raw[t,e['a']]-raw[t,e['b']]
            ratio=np.linalg.norm(delta,axis=1)/e['cap']
            row=dict(case=name,step=t,drop_mm=round(float(drop[t]),4))
            for zone,mask in zones.items():
                row[zone+'_over']=int((ratio[mask]>1.000001).sum())
                row[zone+'_peak_pct']=round(100*max(0,float(ratio[mask].max())-1),3)
            history.append(row)
            points[t]=row
        summary.append(dict(case=name,body=body,mode=info['mode'],mass_g=round(1000*info['mass'],4),
                            loaded_g=round(1000*info['loaded'],4),shared_vertices=info['seam'],
                            hold_steps=last-90,hold_seconds=round((last-90)/60,4),
                            drop90_mm=points[90]['drop_mm'],drop_last_mm=points[last]['drop_mm'],
                            neck90_pct=points[90]['neck_peak_pct'],neck90_over=points[90]['neck_over'],
                            sleeves90_pct=points[90]['sleeves_peak_pct'],torso90_pct=points[90]['torso_peak_pct'],
                            cross=result['cross_frames'],cloth_self=result['fold_frames'],skin_self=result['new_skin'],
                            over=result['over'],first_problem=result['first_any'],failed=result['stop'],
                            edge_a=result.get('edge_a',''),edge_b=result.get('edge_b','')))
assert len(summary)==len(paths)
table(root/'panel-summary.csv',summary)
table(root/'panel-history.csv',history)

# For the zero garment weight cases, localize new self contacts and compare
# the paired skin-only trajectory. Ignore disconnected dummy cloth in control.
skin=[]
for body in 'AC':
    p=paths[f'None-{body}-100-sport']
    regions_list=[line.split()[0] for line in (p/'regions.txt').read_text().splitlines()]
    weights=np.fromfile(p/'regions.bin','<f4',offset=8).reshape(13348,-1)
    faces=np.fromfile(p/'whole.bin','<i4',count=26692*3,offset=8+16*13348).reshape(-1,3)
    for tag in ('belt','control'):
        n=len(trace(p,tag))
        _,_,pairs=audit['check'](p,tag,n)
        initial={(i,j) for t,i,j in pairs if not t}
        new=[(t,i,j) for t,i,j in pairs if (i,j) not in initial]
        unique=sorted({(i,j) for t,i,j in new})
        regions_found={regions_list[weights[faces[[i,j]]].mean((0,1)).argmax()] for i,j in unique}
        skin.append(dict(body=body,contact=int(tag=='belt'),initial=len(initial),
                         new_pairs=len(unique),new_frames=len(set(t for t,i,j in new)),
                         first=min((t for t,i,j in new),default=''),regions=' '.join(sorted(regions_found))))
table(root/'skin-control.csv',skin)
