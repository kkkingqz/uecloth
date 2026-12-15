"""Recorded geometry, original stage-two CPU raster and true-scale section planes."""
from pathlib import Path
import sys
from functools import lru_cache
import numpy as np
from PIL import Image,ImageDraw
from tables import trace,profile

run,library,out=map(Path,sys.argv[1:4])
variant=sys.argv[4]
comparison=sys.argv[5:6]
label,size,track,src,folder=(run/'source.txt').read_text().splitlines()
size=int(size)
sys.argv=['views.py',folder,folder,str(library),str(out)]
sys.path.insert(0,str(Path('Experiments/StockCloth').resolve()))
import views as v
v.phases.update(path0='Сгиб и наклон',path1='Наклон и сгиб')
cases={'T0':('Жёсткое тело',run),'S2_T1':('Только кожа',run),'B3_T2':('Обратная связь',run)}
if variant=='LOD':
    cases={'S2_T2':('Только кожа',run),'B3_T2':('Контакт постоянно',run),'LOD_T2':('Пауза контакта',run)}
if variant=='Refit':
    prev=Path(comparison[0]) if comparison else run.parent/'2026-12-15_19-03-20-039772589Z_A_Teagan_30_common_compression'
    assert (prev/'source.txt').read_text().splitlines()[:3]==['A','30','common']
    cases={'before':('Исходная примерка',prev),'T0':('Новая на жёстком теле',run),'B3_T2':('Новая с откликом',run)}
@lru_cache(None)
def asset(s,m):
    path=cases[m][1]
    g=np.load(Path((path/'source.txt').read_text().splitlines()[3])/f'{s}.npz')
    return np.ascontiguousarray(g['tri'],'i'),np.ascontiguousarray(g['uv'][g['panels']],'f'),trace(path/actual(m),'trace')
def actual(m):return 'B3_T2' if m=='before' else m
v.assets=asset
bodies={m:trace(path/actual(m),'body') for m,(_,path) in cases.items()}
mdata={m:profile(path/actual(m))[0] for m,(_,path) in cases.items()}
navy='#153047'
ochre='#c15222'
blue='#087875'
gray='#8799a6'
v.modes.update({m:f'{name}    /    {actual(m)}' for m,(name,_) in cases.items()})
def section(vertices,faces,z):
    tri=vertices[faces]
    tri=tri[(tri[:,:,2].min(1)<=z)&(tri[:,:,2].max(1)>z)]
    a,b=tri,tri[:,[1,2,0]]
    pick=(a[:,:,2]>z)!=(b[:,:,2]>z)
    a,b=a[pick],b[pick]
    return (a+(b-a)*((z-a[:,2])/(b[:,2]-a[:,2]))[:,None])[:,:2].reshape(-1,2,2)
def diagram(m,i,center,z,span,w,h):
    scale=w/span
    im=Image.new('RGB',(w*2,h*2),'#f3f6f7')
    d=ImageDraw.Draw(im)
    for start in range(-10,11):
        for ax in [0,1]:
            pt=np.array([w,h])
            pt[ax]+=int(scale*2*start)
            step=np.array([0,2*h]) if not ax else np.array([2*w,0])
            d.line([tuple(pt-step),tuple(pt+step)],fill='#dfe6eb',width=2)
    mesh,_,x=asset(size,m)
    for points,faces,color,width in [(v.original[min(i,720)],v.faces,gray,5),(bodies[m][i],v.faces,ochre,6),
                                     (x[i],mesh,blue,6)]:
        if color==blue and 720<i<=840:continue
        lines=(section(points,faces,z)-center)*2*scale+[w,h]
        for p in lines:
            d.line([tuple(pt) for pt in p],color,width)
    return im.resize((w,h),Image.Resampling.LANCZOS)
v.original=v.body
def frame(i,aa=1):
    sheet=Image.new('RGB',(1500,880),'white')
    dx=v.poses[i,0,0,3]
    # Follow the front of the rigid torso through the lean. Identical crop for all three columns.
    lines=section(v.original[i],v.faces,40).reshape(-1,2)
    front=lines[(lines[:,0]>dx+3)&(lines[:,0]<dx+17),1].min()
    phase=v.phases[v.sequence[i]['phase']]
    v.text(sheet,22,12,f'Anny {label[0] if label!="Refit" else "A"}    /    Teagan {size}    /    {phase}',26,True)
    v.text(sheet,1170,15,f'{i/60:5.2f} с     ·     кадр {i:03}',22,True)
    for j,(m,(name,_)) in enumerate(cases.items()):
        v.body=bodies[m]
        left=18+j*492
        v.text(sheet,left,59,name,21,True)
        v.text(sheet,left+372,61,actual(m),18)
        sheet.paste(v.view(size,m,i,480,307,117,(dx,0,32),aa=aa),(left,96))
        for k,(pt,az) in enumerate([(v.point(i,'wrist.L'),12),(v.point(i,'lowerarm01.L'),146)]):
            sheet.paste(v.view(size,m,i,238,166,31,pt,az,aa=aa),(left+k*242,409))
        sheet.paste(diagram(m,i,(dx+10,front+1.25),40,14,480,187),(left,584))
        v.text(sheet,left,780,'Вдавливание до %.2f мм'%mdata[m]['depth_mm'][i],18,True)
    for x0,caption,ink in [(18,'Сечение торса на высоте Z = 40 см    ·    сетка 10 мм',navy),
                           (693,'Исходная кожа',gray),(934,'Текущая кожа',ochre),(1178,'Ткань',blue)]:
        v.text(sheet,x0,832,caption,19,True,ink)
    return sheet

if variant=='main' and size==30:
    def recovery(i):
        m='B3_T2'
        sheet=Image.new('RGB',(1120,626),'white')
        v.text(sheet,22,18,'Teagan 30    /    снятие и возврат нагрузки',27,True)
        v.text(sheet,820,23,f'{(i-720)/60:.2f} с   ·   кадр {i}',20,True)
        v.text(sheet,24,74,'Вещь снята' if 720<i<=840 else 'Вещь надета',22,True,blue)
        v.text(sheet,605,74,'Глубина до %.3f мм'%mdata[m]['depth_mm'][i],22,True,ochre)
        sheet.paste(diagram(m,i,(40,-15.2),40,12,650,394),(20,125))
        d=ImageDraw.Draw(sheet)
        for t in range(6):
            h=495-65*t
            d.line((732,h,1080,h),fill='#cfdae0',width=2)
            v.text(sheet,704,h-11,str(t),15)
        v.text(sheet,702,128,'Максимум, мм',18,True)
        d.line((906,170,906,495),fill=gray,width=2)
        d.line([(732+(j-720)*1.45,495-65*mdata[m]['depth_mm'][j]) for j in range(720,961)],fill=ochre,width=4)
        cx=732+(i-720)*1.45
        cy=495-65*mdata[m]['depth_mm'][i]
        d.ellipse((cx-8,cy-8,cx+8,cy+8),fill=navy)
        for t in (0,1,2,3,4):v.text(sheet,728+t*87,507,str(t)+' с',15)
        for xx,text,ink in [(20,'Шаг сетки 10 мм',navy),(280,'Исходная кожа',gray),(550,'Текущая кожа',ochre),(820,'Ткань',blue)]:
            v.text(sheet,xx,566,text,20,True,ink)
        return sheet
    ims=(recovery(i) for i in range(720,961,2))
    next(ims).save(out/'release.webp',save_all=True,append_images=ims,duration=[33,33,34]*40+[600],loop=0,quality=90,method=2)
    recovery(726).save(out/'release_726.png')
for i in ([40,126,140] if track=='paths' else [300,360,435,480]):
    frame(i,2).save(out/f'compare_{i}.png')
    for m in cases:
        v.body=bodies[m]
        v.detail(size,m,i)
ims=(frame(i) for i in range(0,721,4))
next(ims).save(out/'compare.webp',save_all=True,append_images=ims,duration=[67,67,66]*60+[500],loop=0,quality=84,method=2)
