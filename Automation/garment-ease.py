"""Paired preflight on the archived cuts. No per-person pattern changes."""
import csv,json,os,shutil,sys,subprocess,filecmp
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter

root,grid=map(lambda s:Path(s).resolve(),sys.argv[1:])
out=root/'ease'
out.mkdir()
summary=list(csv.DictReader(open('Docs/Reports/CombinedFit/preflight.csv')))
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
def test(item):
    kind,b,cut=item
    base=grid/b/cut
    p=out/kind/b/cut
    p.mkdir(parents=True)
    for key in ['whole.bin','shirt.npz','rig.bin','rig.npz','input.txt','arm-placement.npy','fabrics.json']:
        shutil.copy(base/key,p/key)
    cfg=json.loads((base/'pattern.json').read_text())
    t=cfg['torso']
    # Add 6 cm girth at all torso levels before size grading.
    t['quarter_width']=[x+1.5 for x in t['quarter_width']]
    if kind=='shape':
        t['neck_half_width']+=1
        t['shoulder_tip'][0]+=1
        t['shoulder_tip'][1]+=1
        t['neck_top']+=1
        t['back_drop']+=1
        cfg['sleeve']['half_circumference']=[x+1 for x in cfg['sleeve']['half_circumference']]
        cfg['sleeve']['centre'][0]+=1
    (p/'pattern.json').write_text(json.dumps(cfg,indent=2))
    def run(script,*args):
        with (p/'run.log').open('a') as log:
            subprocess.run([sys.executable,'Automation/'+script,*args],stdout=log,stderr=log,check=True)
    run('shirt.py',p,cut.split('-')[1],'--redraft')
    assert filecmp.cmp(p/'whole.bin',base/'whole.bin',shallow=False)
    result=[]
    for r in summary:
        if (r['body'],r['cut'])!=(b,cut): continue
        fabric=r['fabric']
        if r['result']!='unresolved' and fabric!='woven':continue
        q=p/fabric
        q.mkdir()
        for key in ['whole.bin','shirt.npz','shirt.bin','pattern.json','input.txt','fabrics.json']:
            shutil.copy(p/key,q/key)
        run('shirt-fit.py',q,fabric,grid)
        def info(path):
            obj=json.loads((path/'fit.json').read_text())
            attempts=obj.get('attempts',[])
            return obj['status'],min((round(a['peak'],6) for a in attempts),default='')
        prev,ratio=info(base/fabric)
        state,new=info(q)
        assert prev==r['outer_fit']
        result.append([kind,b,cut,fabric,prev,state,ratio,new])
    print(kind,b,cut,len(result),flush=True)
    return result

if __name__=='__main__':
    jobs=[(k,b,c) for k in ['girth','shape'] for c in ['width-116','width-108','width-100','width-94'] for b in 'ABCDE']
    with ThreadPoolExecutor(max_workers=10) as pool:
        rows=[row for batch in pool.map(test,jobs) for row in batch]
    for kind,b,cut in jobs:
        for key in ['rest2d.bin','seams.json','pattern.json','shirt.bin']:
            assert filecmp.cmp(out/kind/b/cut/key,out/kind/'A'/cut/key,shallow=False)
    assert len(rows)==74
    with (root/'ease.csv').open('w') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['cut_variant','body','cut','fabric','base','new','min_peak_base','min_peak_new'])
        w.writerows(rows)
    print(Counter((row[0],row[3],row[5]) for row in rows))
