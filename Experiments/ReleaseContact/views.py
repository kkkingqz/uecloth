"""Project recorded static geometry with the same camera as stage 8.2."""
import ctypes as ct
import csv,json,sys
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'GarmentRelease'))
from analyze import load,skin,trace

main,d=map(Path,sys.argv[1:3])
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

def sheet(key,r):
    cases=[('equal','2 подшага'),('four','4 подшага'),('eight','8 подшагов'),('cross8','8 подшагов · уток')]
    if r['mode']=='compressed':cases[0]=('start','Перед отпусканием')
    mode={'compressed':'предварительное сжатие','search':'поиск','bounded':'раскрытие'}[r['mode']]
    title=f"Anny {r['id']}    /    {r['garment'].title()} {r['size']}    /    {mode}"
    render(key,title,[(main,key,test,caption) for test,caption in cases])

def render(filename,title,cases):
    img=Image.new('RGB',(20+575*len(cases),1440),'white')
    pen=ImageDraw.Draw(img)
    def label(left,y,text,size=19,bold=False,color='#193651',limit=552):
        font=ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',size)
        assert pen.textlength(text,font=font)<=limit,text
        pen.text((left,y),text,font=font,fill=color)
    label(20,14,title,29,True,limit=1600)
    label(20,57,'TRP    •    8.3    /    Chaos Cloth    /    Повтор 1    /    Шаг сетки 5 см    /    Одинаковая масса по площади выкройки',20,limit=1900)
    for i,(folder,key,test,caption) in enumerate(cases):
        r=next(a for a in csv.DictReader((folder/'selected.csv').open()) if a['case']+'_'+a['mode']==key)
        g=load(folder,key,r)
        joints=g['joints']
        uv=np.ascontiguousarray(g['uv'][g['panels']],'f')
        left=20+i*575
        trial=key+'_'+('equal' if test=='start' else test)+'_1'
        frame=0 if test=='start' else 330
        states,z=trace(folder,key,1,trial)
        v=np.ascontiguousarray(skin(g,z[frame]),'f')
        x=np.ascontiguousarray(states[frame],'f')
        record=json.loads((folder/'observed'/(trial+'.json')).read_text())
        pairs=record['body'] if frame else 0
        fold=record['fold'] if frame else 0
        p=record['pierce'] if frame else 0.
        label(left,102,caption,24,True)
        sample='<0.01' if pairs and p<.01 else f'{p:.2f}'
        label(left,141,f'Кадр {frame}    /    пик сжатия {z[frame].max()*10:.1f} мм    /    прокол {sample} мм',18)
        label(left,169,f'Пар с телом {int(pairs)}    /    внутри ткани {int(fold)}',18,color='#9a4022')
        def tile(dx,y,w,h,span,focus,az,el,text):
            img.paste(view(v,g['faces'],x,g['tri'],uv,w,h,span,focus,az,el),(left+dx,y))
            label(left+dx+4,y+h+2,text,17,limit=w-4)
        assert -26<x[:,2].min() and x[:,2].max()<81 and abs(x[:,0]).max()<74
        tile(0,206,555,408,150,[0,0,27.5],0,0,'Спереди')
        tile(0,650,555,408,150,[0,0,27.5],180,0,'Сзади')
        tile(0,1096,270,134,36,joints['neck01']-[0,0,3],12,19,'Горловина')
        tile(285,1096,270,134,30,joints['wrist.L'],35,0,'Левая манжета')
        tile(0,1266,270,134,35,joints['upperarm01.L']-[0,0,5],32,0,'Пройма')
        hem=g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())]
        tile(285,1266,270,134,64,[0,0,x[hem,2].mean()+6],15,0,'Низ')
    img.save(out/(filename+'.png'))

if len(sys.argv)==3:
    for key,r in rows.items():sheet(key,r)
else:
    transfer,compressed=map(Path,sys.argv[3:5])
    for garment in ['teagan30','teagan32','teagan34','simon34']:
        choices=[(main,garment+'_A_search','eight','A · поиск'),(transfer,garment+'_B_search','eight','B · поиск')]
        if garment=='simon34':
            choices.append((main,'simon34_E_bounded','eight','E · раскрытие'))
        elif garment=='teagan30':
            choices.append((compressed,'teagan30_L_compressed','eight','L · сжатый старт'))
        else:
            choices.extend((transfer,garment+'_'+body+'_search','eight',body+' · поиск') for body in 'HT')
        render(garment+'_Anny_shapes',garment.title()+'    /    Перенос между фигурами    /    8 подшагов',choices)
        if garment=='simon34':continue
        key=garment+'_A_bounded'
        render(garment+'_A_wrist',garment.title()+'    /    Anny A    /    Манжета    /    8 подшагов',[
            (main,garment+'_A_search','eight','Поиск'),
            (transfer,key,'eight','Раскрытие'),
            (transfer,key,'wrist8','Раскрытие с удержанием')])
