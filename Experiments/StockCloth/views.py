"""Plots and optional timed playback from the first saved trace of each mode."""
import csv
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

source,bd,library,out=map(Path,sys.argv[1:5])
out.mkdir(exist_ok=True)
draw=ct.CDLL(str(library.resolve())).draw
P=ct.c_void_p
draw.argtypes=[P,P,ct.c_int,ct.c_int]+[ct.c_float]*5+[ct.c_int,P,ct.c_int,P,P,ct.c_int]
draw.restype=None
sk=np.load(source/'skeleton.npz')
body=np.load(bd/'body.npy',mmap_mode='r')
faces=sk['faces'].astype('i')
sequence=list(csv.DictReader(open(source/'scenario.csv')))
poses=sk['poses']
phases=dict(hold='Покой',slow='Медленный сгиб',fast='Быстрый сгиб',lean='Наклон',turn='Поворот',walk='Смещение',rest='Возврат к покою')
modes=dict(initial='Нулевой отступ тела',one='1 подшаг',base='2 подшага',substeps='4 подшага',
           iterations='8 итераций',thick='Контакт 3,5 мм',warp='Жёсткая основа',distance='Max Distance 2 см',tether='Длинные связи',
           rest3d='Покой из 3D',skin='Перенос по костям')
runs={}
for d in sorted(source.parent.glob('*Z_Teagan_*_720steps')):
    if not (d/'SHA256SUMS').exists():continue
    s,mode=d.name.split('_')[-3:-1]
    if mode=='base' and 'SelfCollisionKinematicColliderThickness' not in (d/'StockCloth.cpp').read_text():mode='initial'
    runs[int(s),mode]=d


@lru_cache(None)
def assets(size,mode):
    g=np.load(source/f'{size}.npz')
    tri=np.ascontiguousarray(g['tri'],'i')
    uv=np.ascontiguousarray(g['uv'][g['panels']],'f')
    trace=np.memmap(runs[size,mode]/'trace_1.bin',mode='r',dtype='f').reshape(721,-1,3)
    return tri,uv,trace


def view(s,mode,i,w,h,span,focus,az=0,el=0,aa=2):
    tri,uv,trace=assets(s,mode)
    width,height=w*aa,h*aa
    color=np.full((height,width,3),[234,240,245],dtype='uint8')
    depth=np.full((height,width),-np.inf,dtype='f')
    c,t=np.cos(np.deg2rad(az)),np.sin(np.deg2rad(az))
    a,b=np.cos(np.deg2rad(el)),np.sin(np.deg2rad(el))
    x,y,z=focus
    for n,(v,f) in enumerate([(body[i],faces),(trace[i],tri)]):
        draw(color.ctypes.data,depth.ctypes.data,width,height,width/span,c*x+t*y,a*z-b*(t*x-c*y),
             np.deg2rad(az),np.deg2rad(el),len(v),v.ctypes.data,len(f),f.ctypes.data,uv.ctypes.data,n)
    return Image.fromarray(color).resize((w,h),Image.Resampling.LANCZOS)


@lru_cache(None)
def font(px,bold):
    return ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',px)


def text(sheet,x,y,label,px=18,bold=False,ink='#18384a'):
    ImageDraw.Draw(sheet).text((x,y),label,font=font(px,bold),fill=ink)


def point(i,bone):
    j=sk['labels'].tolist().index(bone)
    return (poses[i,j]@np.r_[sk['heads'][j],1])[:3]


def detail(s,mode,i):
    sheet=Image.new('RGB',(1480,936),'white')
    text(sheet,24,16,f'Teagan {s}    /    {modes[mode]}',31,True)
    text(sheet,24,63,f'{phases[sequence[i]["phase"]]}    ·    кадр {i}    ·    {i/60:.3f} с    ·    повтор 1    ·    разметка ткани через 5 см',19)
    dx=poses[i,0,0,3]
    wrist=point(i,'wrist.L')
    elbow=point(i,'lowerarm01.L')
    close=[('Кисть',wrist,36,12),('Локоть',elbow,36,48),
           ('Пройма',point(i,'upperarm01.L')+[1,0,-5],34,20),
           ('Горловина',point(i,'spine01')+[0,0,11],30,0),
           ('Низ',(dx,-7,10),49,0),('Спинка',(dx,0,33),54,180)]
    sheet.paste(view(s,mode,i,1432,448,220,(dx,0,28)),(24,104))
    for j,(name,center,span,az) in enumerate(close):
        x=24+j*240
        text(sheet,x,572,name,19,True)
        sheet.paste(view(s,mode,i,232,308,span,center,az),(x,606))
    sheet.save(out/f'{s}_{mode}_{i:03d}.png')


def compare(s,choices):
    sheet=Image.new('RGB',(1600,164+len(choices)*302),'white')
    text(sheet,24,15,f'Anny A    /    Teagan {s}    /    положение ткани',31,True)
    text(sheet,24,62,'Одна и та же выкройка    ·    шаг 18 мм    ·    вид спереди    ·    повтор 1    ·    разметка через 5 см',19)
    for j,name in enumerate(['Покой, 5 с','Быстрый сгиб, 7,25 с','Наклон, 8 с']):
        text(sheet,28+524*j,109,name,21,True)
    for k,mode in enumerate(choices):
        y=147+k*302
        for j,i in enumerate((300,435,480)):
            x=24+524*j
            sheet.paste(view(s,mode,i,510,286,132,(0,0,28)),(x,y))
            ImageDraw.Draw(sheet).rectangle((x,y,x+224,y+27),fill='#18384a')
            text(sheet,x+9,y+3,modes[mode],15,True,'white')
    sheet.save(out/f'comparison_{s}.png')


def movie(s,choices):
    def frames():
        for i in range(0,721,4):
            sheet=Image.new('RGB',(1260,644),'white')
            dx=poses[i,0,0,3]
            text(sheet,18,9,f'Teagan {s}    /    {phases[sequence[i]["phase"]]}    /    {i/60:.2f} с    /    кадр {i}',23,True)
            for j,mode in enumerate(choices):
                x=16+j*620
                text(sheet,x,52,modes[mode],19,True)
                sheet.paste(view(s,mode,i,608,346,132,(dx,0,28),aa=1),(x,84))
                for col,(pt,az) in enumerate([(point(i,'wrist.L'),10),(point(i,'lowerarm01.L'),44)]):
                    sheet.paste(view(s,mode,i,300,194,37,pt,az,aa=1),(x+308*col,440))
            yield sheet
    gen=frames()
    next(gen).save(out/f'playback_{s}_{"_".join(choices)}.webp',save_all=True,append_images=gen,
                   duration=[67,67,66]*60+[500],quality=82,method=2,loop=0)


for arg in sys.argv[5:]:
    size,action,*args=arg.split(',')
    size=int(size)
    if action=='compare':compare(size,args)
    elif action=='movie':movie(size,args)
    else:
        for i in args:detail(size,action,int(i))
