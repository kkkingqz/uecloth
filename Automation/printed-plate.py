"""Matched views from the software depth buffer used in the local replay."""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
import sys,numpy as np,json
out=Path(sys.argv[1])
meta=json.loads((out/'preview.json').read_text())
bg=(18,29,40)
canvas=np.full((1392,1640,3),bg,dtype='u1')
for j,key in enumerate(['elbow','heat']):
    for i in [0,1]:
        frame=np.fromfile(out/f'{key}-{i}.rgba','u1').reshape(536,780,4)
        a,b=176+j*561,30+800*i
        canvas[a:a+536,b:b+780]=np.where(frame[:,:,3:]>0,frame[:,:,:3],(26,42,56))
im=Image.fromarray(canvas)
d=ImageDraw.Draw(im)
def label(x,y,s,n=27,c='#eaf2fa',bold=False):
    d.text((x,y),s,font=ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',n),fill=c)
label(37,22,'Anny A    /    Искажение рисунка на локте',39,bold=True)
label(38,80,'Узкий рукав   •   3,10 с   •   Одна запись T2 со сглаживанием кожи, два способа поправить ткань',24,'#adc2d4')
for i,(key,name) in enumerate([('smooth','Локальная поправка'),('spread','Распределённая поправка')]):
    peak=meta['sport-'+key]['peak'][93]
    label(35+800*i,129,name+'   ·   пик '+f'{peak:.1f}'.replace('.',',')+'%',27,bold=True)
for i,(title,color) in enumerate([('До 1%','#5ccac8'),('1–3%','#f5cd6e'),('3–5%','#ff985a'),('Свыше 5%','#ff5a62')]):
    label(41+i*226,1300,title,24,color,True)
label(40,1346,'Цвет показывает изменение длины в наиболее затронутом направлении относительно исходной ткани T2.',23,'#bdcedc')
im.save(out/'Anny-A-Print.png')
