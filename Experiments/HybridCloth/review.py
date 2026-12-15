"""Use stage two's camera, timing, depth and lighting for the review."""
import sys
import csv
from pathlib import Path

root,track,action=sys.argv[5:]
root=Path(root)
sys.argv=sys.argv[:5]
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'StockCloth'))
import views as v

v.modes=dict(stock='Chaos · 4 подшага',skin='B0 · скелет',raw='B1 · поворот',pose='B1 · по шагам',
             slide='B1 · сдвиг',fixed='B2 · карта',smooth='B2 · переход',glide='По шагам + сдвиг')
v.phases.update(path0='Через сгиб руки',path1='Через наклон корпуса')
for size in (32,34):
    if track=='common':
        records=csv.DictReader(open('Docs/Reports/StockCloth/serial/sources.csv'))
        record=next(item for item in records if int(item['size'])==size)
        v.runs[size,'stock']=v.source.parent/record['run']
    for run in sorted(root.glob(f'*Z_{track}_{size}_*_720steps')):
        if not (run/'SHA256SUMS').exists():continue
        mode=run.name.split('_')[-2]
        if mode in ('fixed','smooth') and 'Frame zero' not in (run/'HybridCloth.cpp').read_text():continue
        v.runs[size,mode]=run
    if action=='pre':
        v.movie(size,['stock','skin'])
        v.movie(size,['raw','slide'])
        for mode in ['skin','raw','slide','stock','pose']:
            for i in [300,360,435,480]:v.detail(size,mode,i)
    elif action=='finish':
        v.compare(size,list(v.modes))
        v.movie(size,['fixed','smooth'])
        v.movie(size,['slide','glide'])
        for mode in ['fixed','smooth','glide']:
            for i in [300,360,435,480,540,600]:v.detail(size,mode,i)
    if action in ("finish","elbow"):
        sheet=v.Image.new('RGB',(1520,960),'white')
        v.text(sheet,24,16,f'Teagan {size}   /   сгиб локтя   /   кадр 360   /   6 с',30,True)
        for k,mode in enumerate(v.modes):
            x,y=24+373*(k%4),76+438*(k//4)
            v.text(sheet,x,y,v.modes[mode],20,True)
            for j,az in enumerate([44,146]):
                sheet.paste(v.view(size,mode,360,356,192,35,v.point(360,'lowerarm01.L'),az),(x,y+33+j*197))
        sheet.save(v.out/f'elbow_{size}.png')
    elif action=="paths":
        v.movie(size,['slide','smooth'])
        for mode in ['slide','glide']:
            for i in [40,140]:v.detail(size,mode,i)
    elif action!="pre":raise ValueError(action)
