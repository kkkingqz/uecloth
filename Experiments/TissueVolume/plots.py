"""Plot data from the first repeat. Same camera and scale for all variants."""
from pathlib import Path
import sys,ctypes as ct,json
from PIL import Image,ImageDraw,ImageFont
import numpy as np
from profiles import GRID
from readback import inputs,states,skin

src,out=map(Path,sys.argv[1:3])
op=sys.argv[3]
review=out/'review'
review.mkdir(exist_ok=True)
colors=['#334766','#007f82','#c3561a']
names=['T1 · Вдавливание','T2 · Соседние точки','По зоне · За границу контакта']
def label(x,y,s,size=20,c='#163349',bold=False,limit=1900):
    font=ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',size)
    assert pen.textlength(s,font=font)<=limit,s
    pen.text((x,y),s,font=font,fill=c)

def diagram(records):
    global pen
    img=Image.new('RGB',(1660,1130),'white')
    pen=ImageDraw.Draw(img)
    figure=records[0][-1]['id']
    mode=records[0][2]
    label(38,22,'8.4    /    Anny '+figure+'    /    '+('Обычная глубина' if mode==1 else 'Удвоенная глубина и отклик'),32,bold=True)
    label(38,75,'Смещение кожи, мм    •    Плюс — наружу, минус — внутрь    •    Полоса давления 60 мм    •    Кадр 330',22)
    for i,title in enumerate(names):
        label(38+485*i,123,title,23,colors[i],True)
    for area,title,y in [('arm','Плечо     ·     от плечевого сустава к локтю',188),('waist','Талия     ·     от таза к груди',628)]:
        label(38,y,title,23,bold=True)
        left=100
        px=lambda v:left+(v+110)*6.8
        py=lambda v:y+122-v*(36 if mode==1 else 22)
        bottom=py(-6 if mode==1 else -12)
        pen.rectangle((px(-30),py(2),px(30),bottom),fill='#eaf0f4')
        for dx in [-100,-75,-50,-30,0,30,50,75,100]:
            pen.line((px(dx),py(2),px(dx),bottom),fill=('#9baebb' if abs(dx)==30 else '#dbe4e9'),width=2)
            label(px(dx)-16,bottom+8,str(dx),18)
        for dy in range(-6 if mode==1 else -12,3,2):
            pen.line((left,py(dy),px(110),py(dy)),fill='#99b0bf' if dy==0 else '#dee6eb',width=2)
            label(42,py(dy)-11,str(dy),18)
        for j,args in enumerate(records):
            data=np.load(src/'observed'/(args[3]+'_'+area+'.npy'))
            use=(abs(GRID)<=110)&np.isfinite(data).any(0)
            curve=np.nanmedian(data[:,use],axis=0)
            pen.line([(px(a),py(b)) for a,b in zip(GRID[use],curve)],fill=colors[j],width=5-j,joint='curve')
    label(38,1070,'По горизонтали — расстояние от центра полосы, мм. Линии показывают медиану 72 сечений в каждой точке.',21)
    img.save(review/f'band_{figure}_{mode}.png')

draw=ct.CDLL(str(out.resolve()/'raster.so')).draw
P=ct.c_void_p
draw.argtypes=[P,P,ct.c_int,ct.c_int]+[ct.c_float]*5+[ct.c_int,P,ct.c_int,P,P,ct.c_int]
draw.restype=None
def view(v,f,x,t,uv,w,h,span,center,az,el):
    w2,h2=2*w,2*h
    color=np.full((h2,w2,3),[234,240,245],dtype='uint8')
    depth=np.full((h2,w2),-np.inf,dtype='f')
    c,s=np.cos(np.deg2rad(az)),np.sin(np.deg2rad(az))
    a,b=np.cos(np.deg2rad(el)),np.sin(np.deg2rad(el))
    i,j,k=center
    for layer,(verts,tri) in enumerate([(v,f),(x,t)]):
        draw(color.ctypes.data,depth.ctypes.data,w2,h2,w2/span,c*i+s*j,a*k-b*(s*i-c*j),
             np.deg2rad(az),np.deg2rad(el),len(verts),verts.ctypes.data,len(tri),tri.ctypes.data,uv.ctypes.data,layer)
    return Image.fromarray(color).resize((w,h),Image.Resampling.LANCZOS)

def garment(records):
    global pen
    img=Image.new('RGB',(1830,1616),'white')
    pen=ImageDraw.Draw(img)
    r=records[0][-1]
    mode=records[0][2]
    caption='Обычная глубина' if mode==1 else 'Удвоенная глубина и отклик'
    label(20,15,f"Anny {r['id']}    /    {r['garment'].title()} {r['size']}    /    {caption}",30,bold=True)
    label(20,60,'Кадр 330    •    Повтор 1    •    Сетка 5 см    •    Потеря объёма после сжатия и частичного возврата',21)
    for j,args in enumerate(records):
        g,states_x,z=states(*args)
        t=g['tri']
        v=np.ascontiguousarray(skin(g,z[330]),'f')
        x=np.ascontiguousarray(states_x[-1],'f')
        uv=np.ascontiguousarray(g['uv'][g['panels']],'f')
        joints=g['joints']
        record=json.loads((src/'observed'/(args[3]+'.json')).read_text())
        left=20+j*604
        label(left,108,names[j],24,colors[j],True)
        label(left,149,f"Внутрь {record['depth_mm']:.2f} мм  /  Наружу {abs(record['rise_mm']):.2f} мм  /  Потеря {record['loss_ml']:.0f} мл",19,limit=584)
        label(left,179,f"Пар с телом {record['body']:.0f}   /   Внутри ткани {record['fold']:.0f}",18)
        def tile(dx,y,w,h,span,focus,az,el,text):
            img.paste(view(v,g['faces'],x,t,uv,w,h,span,focus,az,el),(left+dx,y))
            label(left+dx+4,y+h+2,text,17,limit=w-4)
        assert -29<x[:,2].min() and x[:,2].max()<87 and abs(x[:,0]).max()<79
        tile(0,220,584,440,160,[0,0,29],0,0,'Спереди')
        tile(0,700,584,440,160,[0,0,29],180,0,'Сзади')
        tile(0,1175,284,170,32,joints['neck01']-[0,0,3],12,19,'Горловина')
        tile(300,1175,284,170,31,joints['wrist.L'],35,0,'Левая манжета')
        tile(0,1384,184,182,28,joints['upperarm01.L']-[0,0,5],32,0,'Пройма')
        tile(198,1384,184,182,27,joints['lowerarm01.L'],125,5,'Локоть')
        hem=g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())]
        tile(396,1384,188,182,55,[0,0,x[hem,2].mean()+6],15,0,'Низ')
    img.save(review/('cloth_'+r['case']+'_'+str(mode)+'.png'))

series=[a for a in inputs(src) if a[3].endswith('_1')]
for i in range(0,len(series),3):
    records=series[i:i+3]
    assert [a[4][-1] for a in records]==['1','2','3']
    (diagram if op=='band' else garment)(records)
