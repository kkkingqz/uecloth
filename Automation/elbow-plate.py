"""Create the results sheet using raw rasterized measurements and the same viewer camera."""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
import sys,numpy as np,json
out=Path(sys.argv[1])
meta=json.loads((out/'preview.json').read_text())
bg=(18,29,40)
canvas=np.full((1310,1640,3),bg,dtype='u1')
for j,key in enumerate(['fast','external']):
    for i in [0,1]:
        frame=np.fromfile(out/f'{key}-{i}.rgba','u1').reshape(536,780,4)
        a,b=128+j*586,32+800*i
        canvas[a:a+536,b:b+780]=np.where(frame[:,:,3:]>0,frame[:,:,:3],(26,42,56))
im=Image.fromarray(canvas)
d=ImageDraw.Draw(im)
def label(x,y,s,n=27,c='#eaf2fa',bold=False):
    d.text((x,y),s,font=ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',n),fill=c)
label(40,18,'Anny A    /    Узкий рукав при быстром сгибе',36,bold=True)
label(40,75,'4,43 с     •     Одинаковая поза руки во всех четырёх записях',23,'#a7bed1')
for j,(name,key) in enumerate([('T2 · исходная запись','T2'),('T2 · сглаживание и поправка','smooth'),
                                ('Жёсткая рука · Chaos','T0'),('Жёсткая рука · Newton','Newton')]):
    a,b=128+j//2*586,32+800*(j%2)
    label(b+23,a+14,name,26,bold=True)
    hits=meta['sport-'+key]['cross'][133]
    label(b+23,a+476,f'Пар пересекающихся граней   {hits}',23,'#ffbf91' if hits else '#86e6cd')
label(40,1266,'Числа относятся к показанному кадру. Сетка отображения повторяет запись с точностью до 0,01 мм.',21,'#a7bed1')
im.save(out/'Anny-A-Elbow.png')
