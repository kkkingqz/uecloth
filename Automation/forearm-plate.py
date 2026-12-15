"""Draw the documented side-by-side data plate from the JS depth buffers."""
from PIL import Image,ImageFont,ImageDraw
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
bg=(19,32,44)
rgb=np.full((1140,2136,3),bg,dtype='uint8')
for j,state in enumerate(('true','false')):
    for i in range(3):
        a=np.fromfile(root/f'{state}-{i}.rgba','u1').reshape(446,672,4)
        y=165+438*j
        x=36+696*i
        rgb[y:y+446,x:x+672]=np.where(a[:,:,3:]>0,a[:,:,:3],bg)
im=Image.fromarray(rgb)
d=ImageDraw.Draw(im)
def label(x,y,msg,n,color='#eef6ff'):
    d.text((x,y),msg,font=ImageFont.truetype('DejaVuSans.ttf',n),fill=color)
label(75,38,'ANNY A     /     Манжета 169 мм     /     Удержание на 3-й секунде',40)
for i,(title,detail) in enumerate([('Жёсткая опора','Без смещения кожи'),('Вдавливание','До 3,74 мм внутрь'),('Вдавливание и подъём краёв','До 3,74 мм внутрь и 1,35 мм наружу')]):
    x=i*696+75
    label(x,127,title,32,'#8de4ca')
    label(x,1040,detail,27)
label(75,564,'Ниже та же поза со скрытой тканью',25,'#a9bdd0')
im.save(root/'Anny-A-Forearm.png')
