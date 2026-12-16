"""Show recorded, signed skin displacement with each meridian aligned to the hem."""
from pathlib import Path
import sys,numpy as np
from PIL import Image,ImageDraw,ImageFont
from profiles import cut,hem,read_zone
from readback import inputs,states

d,out=map(Path,sys.argv[1:])
grid=np.arange(-400,125.01,.5)
def label(x,y,s,sz=19,bold=False):
    font=ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',sz)
    pen.text((x,y),s,font=font,fill='#163349')

def palette(v):
    neutral=np.array([239,242,245])
    target=np.where((v>0)[...,None],[218,85,14],[26,92,160])
    weight=np.minimum(1,abs(v[...,None])/2)
    return np.where(np.isfinite(v[...,None]),neutral*(1-weight)+target*weight,[159,165,170]).astype('uint8')

for args in inputs(d):
    _,key,m,name,test,r=args
    if not name.endswith('_1'):continue
    j=int(test[-1])-1
    g,x,z=states(*args)
    if j==0:
        img=Image.new('RGB',(1640,1190),'white')
        pen=ImageDraw.Draw(img)
        title=f"Anny {r['id']}    /    {r['garment'].title()} {r['size']}    /    "+('Обычная глубина' if m==1 else 'Удвоенная глубина и отклик')
        label(36,17,title,31,True)
        label(36,72,'Кожа у нижнего края одежды    •    Кадр 330    •    Повтор 1    •    Направление по горизонтали — вокруг тела',22)
        label(36,120,'Внутрь от 2 мм',19,True)
        img.paste(Image.fromarray(palette(np.linspace(-2,2,420)[None])).resize((420,23)),(218,121))
        label(657,120,'Наружу от 2 мм',19,True)
        label(910,120,'Серый — нет сечения    /    Линия — край вещи',19)
        zone=read_zone(d,key,g,r,'extended')
        table=cut(g,zone,'waist',grid)
    origins=hem(g,x[-1],table)
    full=np.load(d/'observed'/(name+'_waist_extended.npy'))
    # Angle 0 points to -X, 90 degrees to -Y (front).
    data=np.column_stack([np.interp(z0+np.arange(70,-71,-.5),grid,y,left=np.nan,right=np.nan)
                          for z0,y in zip(origins,full)])
    y0=210+320*j
    label(36,y0-45,['T1 · Вдавливание','T2 · Соседние точки','По зоне · За границу контакта'][j],23,True)
    img.paste(Image.fromarray(palette(data)).resize((1440,240),Image.Resampling.NEAREST),(140,y0))
    for k in range(0,1440,16):pen.line((140+k,y0+120,148+k,y0+120),fill='#29343e',width=2)
    for delta,title in [(0,'+70 мм'),(109,'Край'),(216,'−70 мм')]:label(35,y0+delta,title,18)
    for v,title in [(0,'Бок'),(360,'Перед'),(720,'Бок'),(1080,'Спина')]:label(140+v,y0+243,title,16)
    if j==2:
        label(36,1140,'Верх — под одеждой, низ — за её краем. Цвет показывает смещение по нормали относительно исходного тела.',21)
        img.save(out/'review'/('hem_'+r['case']+'_'+str(m)+'.png'))
