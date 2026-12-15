"""Matched back views and the actual affected face outlines at the same frame."""
from pathlib import Path
import sys,numpy as np
from PIL import Image,ImageDraw
from study import c
run,fits,lib,base,loc=map(Path,sys.argv[1:])
out=c.fresh('Simon_34_back_hem_review')
print(out,flush=True)
sys.path.insert(0,str(c.stock))
sys.argv=['views',str(base/'common'),str(base/'common'),str(lib),str(out)]
import views as v
labels=dict(closed='Застёгнуты все 8',relaxed='Верхние 3 открыты',open='Открыты все 8')
rows=[]
for track,i in [('common',483),('paths',127)]:
    sheet=Image.new('RGB',(1480,800),'white')
    v.text(sheet,22,14,'Simon 34    /    Нижний край спинки',27,True)
    v.text(sheet,913,21,f'{track}    ·    кадр {i}    ·    {i/60:.2f} c',21,True)
    for j,k in enumerate(labels):
        name=track+'_'+k
        x=22+j*484
        v.text(sheet,x,74,labels[k],22,True,ink='#047c7c')
        p=fits/(k+'_1')/'paths'
        g=np.load(p/'34.npz')
        def read(f):return np.memmap(run/name/f,'f','r').reshape(721,-1,3)
        cloth=read('trace_1.bin')
        v.body=read('body_1.bin')
        v.assets=lambda s,k:(np.ascontiguousarray(g['tri'],'i'),np.ascontiguousarray(g['uv'][g['panels']],'f'),cloth)
        hits=np.genfromtxt(loc/name/'locations.csv',delimiter=',',names=True,dtype=None,encoding='utf8')
        subset=hits[hits['piece']=='back']
        ids=np.unique(subset['cloth'][subset['frame']==i])
        uv=g['uv'][g['panels'][subset['cloth']]]
        rows.append([name,round((65-uv[...,1].min())*10,3),i,len(ids)])
        sheet.paste(v.view(34,k,i,468,333,84,(0,0,31),180),(x,112))
        crop=v.view(34,k,i,468,228,42,(0,0,10),180)
        draw=ImageDraw.Draw(crop)
        for tri in g['tri'][ids]:
            points=[(234-a*468/42,114+(10-z)*468/42) for a,b,z in cloth[i,tri]]
            draw.line(points+points[:1],fill='#ff6037',width=2)
        sheet.paste(crop,(x,451))
        v.text(sheet,x,695,f'Затронуто граней спинки   {len(ids)}',18,True)
    v.text(sheet,22,749,'Внизу отмечены целые треугольники с пересечением. Контур показывает расположение дефекта и завышает его площадь.',18)
    sheet.save(out/(track+'_hem.png'))
import csv
with (out/'hem.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['case','max_inland_mm','frame','faces'])
    w.writerows(rows)
