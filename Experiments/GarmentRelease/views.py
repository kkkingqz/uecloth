"""Project recorded static geometry with the same camera as stage 8.2."""
import ctypes as ct
import csv,json,sys
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from analyze import load,skin,trace

main,depth,diag,d=map(Path,sys.argv[1:5])
draw=ct.CDLL(str(d.resolve()/'raster.so')).draw
P=ct.c_void_p
draw.argtypes=[P,P,ct.c_int,ct.c_int]+[ct.c_float]*5+[ct.c_int,P,ct.c_int,P,P,ct.c_int]
draw.restype=None
out=d/'review'
out.mkdir(exist_ok=True)
rows={r['case']+'_'+r['mode']:r for r in csv.DictReader((main/'selected.csv').open())}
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

def sheet(name,compare):
    key=name+'_bounded'
    r=rows[key]
    g=load(main,key,r)
    joints=g['joints']
    f=g['faces']
    t=g['tri']
    uv=np.ascontiguousarray(g['uv'][g['panels']],'f')
    if compare:
        specs=[(depth,key,0,'Жёсткое тело'),(main,key,1,'Исходная глубина'),
               (depth,key,2,'Лимит ×2'),(depth,key,3,'Глубина и отклик ×2')]
    else:
        specs=[(main,key,-1,'До отпускания')]
        if name+'_search' in rows:specs.append((main,name+'_search',1,'После поиска'))
        specs.append((main,key,1,'После раскрытия'))
    w=630
    img=Image.new('RGB',(18+len(specs)*(w+18),1616),'#ffffff')
    pen=ImageDraw.Draw(img)
    def label(x,y,text,size=20,bold=False,color='#193651',limit=w):
        font=ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',size)
        assert pen.textlength(text,font=font)<=limit,(text,limit)
        pen.text((x,y),text,font=font,fill=color)

    title=f"Anny {r['id']}    /    {r['garment'].title()} {r['size']}    /    Chaos Cloth"
    label(18,11,title,28,True,limit=1100)
    label(18,51,'8.3    •    Повтор 1    /    0,5 с отпускания и 5 с под весом    /    разметка 5 см',19,limit=1100)
    for i,(folder,choice,mode,caption) in enumerate(specs):
        left=18+(w+18)*i
        m=str(1 if mode<0 else mode)
        lab=f'{choice}_{m}_1'
        frames,z=trace(folder,choice,m,lab)
        step=0 if mode<0 else -1
        x=np.ascontiguousarray(frames[step],'f')
        v=np.ascontiguousarray(skin(g,z[step]),'f')
        assert -25<x[:,2].min() and x[:,2].max()<83 and abs(x[:,0]).max()<73
        label(left,93,caption,22,True)
        if step==0:status='Кадр 0    /    исходная несжатая поверхность'
        else:
            record=diag/('pairs' if folder==main else 'depth')/(lab+'.json')
            status=f"Кадр 330    /    вдавливание {z[step].max(initial=0)*10:.1f} мм"
            if record.exists():
                info=json.loads(record.read_text())
                status+=f"    /    прокол {info['depth_end']:.2f} мм"
        label(left,128,status,18)
        def tile(dx,y,width,height,span,focus,az,el,text):
            img.paste(view(v,f,x,t,uv,width,height,span,focus,az,el),(left+dx,y))
            label(left+dx+7,y+height+2,text,17)
        tile(0,165,w,474,146,[0,0,29],0,0,'Спереди')
        tile(0,675,w,474,146,[0,0,29],180,0,'Сзади')
        tile(0,1184,310,170,40,joints['neck01']-[0,0,3],12,19,'Горловина')
        tile(320,1184,310,170,31,joints['wrist.L'],35,0,'Левая манжета')
        tile(0,1388,200,184,26,joints['lowerarm01.L'],125,5,'Локоть')
        tile(211,1388,200,184,28,joints['upperarm01.L']-[0,0,5],32,0,'Пройма')
        tile(422,1388,208,184,64,[0,0,-1],25,0,'Нижний край')

    path=out/(name+('_depth' if compare else '')+'.png')
    img.save(path,compress_level=2)
    print(path.name,flush=True)
group=sys.argv[5] if len(sys.argv)>5 else 'all'
for key in rows:
    if not key.endswith('_bounded'):continue
    name=key.rsplit('_',1)[0]
    if group in ('all','pairs',name):sheet(name,False)
    if group in ('all','depth') and (depth/(key+'_3_1.csv')).exists():sheet(name,True)
