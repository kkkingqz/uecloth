"""Matched views of the recorded UE meshes. Gold dots mark constrained pairs only."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image,ImageDraw
run,fits,library,base,out=map(Path,sys.argv[1:6])
track=sys.argv[6]
out=out/track
sys.path.insert(0,str(Path('Experiments/StockCloth').resolve()))
sys.argv=['views',str(base/track),str(base/track),str(library),str(out)]
import views as v
v.phases.update(path0='Сначала сгиб',path1='Сначала наклон')
names=dict(closed='Застёгнуты все 8',relaxed='Верхние 3 открыты',open='Открыты все 8')
def saved(p,f):
    return np.memmap(p/f,'f','r').reshape(721,-1,3)
def load(k):
    d=run/(track+'_'+k)
    p=fits/(k+'_1')/'paths'
    g=np.load(p/'34.npz')
    m=np.fromfile(d/'bones.bin','f').reshape(721,-1,3,4)
    tri=g['tri']
    uv=g['uv'][g['panels']]
    cloth=saved(d,'trace_1.bin')
    left,right=np.load(p/'front.npz')['snap']
    gap=10*np.linalg.norm(cloth[:,left[0]]-cloth[:,right[0]],axis=-1)
    # Small discs for the seam anchors, with the same depth test as the cloth.
    for a,b in zip(left,right):
        if a!=b:continue
        phi=np.arange(16)*np.pi/8
        marker=np.vstack(([0,-.32,0],np.c_[.54*np.cos(phi),np.full(16,-.15),.54*np.sin(phi)]))
        j=np.arange(16)
        tri=np.vstack([tri,cloth.shape[1]+np.c_[j*0,j+1,(j+1)%16+1]])
        uv=np.concatenate([uv,np.full((16,3,2),22.5)])
        cloth=np.concatenate([cloth,(cloth[:,a:a+1]+marker).astype('f')],axis=1)
    return m,saved(d,'body_1.bin'),(np.ascontiguousarray(tri,'i'),np.ascontiguousarray(uv,'f'),cloth),gap
data={k:load(k) for k in names}
v.assets=lambda s,k:data[k][2]
def select(k,i):
    v.poses,v.body=data[k][:2]
    return v.poses[i,0,0,3]
def title(i):
    return f'{v.phases[v.sequence[i]["phase"]]}    /    кадр {i}    /    {i/60:.2f} с'
def frame(i,aa=1):
    sheet=Image.new('RGB',(1480,932),'white')
    v.text(sheet,22,15,'SIMON   /   34      ·      Anny A',28,True)
    v.text(sheet,818,22,title(i),21,True)
    for j,(k,name) in enumerate(names.items()):
        dx=select(k,i)
        x=22+j*484
        v.text(sheet,x,74,name,22,True,ink='#047c7c')
        sheet.paste(v.view(34,k,i,468,324,144,(dx,0,38),aa=aa),(x,114))
        sheet.paste(v.view(34,k,i,468,410,58,(dx,0,43),aa=aa),(x,444))
        v.text(sheet,x,866,'Верхняя пара   %.1f мм'%data[k][3][i],18,True)
    v.text(sheet,22,900,'Золотые точки отмечают связи полочек. Шаг сетки на лекалах 5 см. Расстояние измерено в 3D.',17)
    return sheet
def details(k,i):
    dx=select(k,i)
    sheet=Image.new('RGB',(1480,936),'white')
    v.text(sheet,24,16,'Simon 34    /    '+names[k],31,True)
    v.text(sheet,24,63,title(i)+'    /    повтор 1',19)
    close=[('Кисть',v.point(i,'wrist.L'),36,12),('Локоть',v.point(i,'lowerarm01.L'),36,48),
           ('Пройма',v.point(i,'upperarm01.L')+[1,0,-5],34,20),
           ('Воротник',v.point(i,'spine01')+[0,0,11],34,0),
           ('Низ',(dx,-7,10),49,0),('Спинка',(dx,0,33),54,180)]
    sheet.paste(v.view(34,k,i,1432,448,235,(dx,0,34)),(24,104))
    for j,(name,center,span,az) in enumerate(close):
        x=24+j*240
        v.text(sheet,x,572,name,19,True)
        sheet.paste(v.view(34,k,i,232,308,span,center,az),(x,606))
    sheet.save(out/f'34_{k}_{i:03d}.png')
for i in ([300,360,435,480] if track=='common' else [20,40,140,160]):
    frame(i,2).save(out/f'compare_{i}.png')
    for k in names:details(k,i)
ims=(frame(i) for i in range(0,721,4))
next(ims).save(out/'motion.webp',save_all=True,append_images=ims,duration=[67,67,66]*60+[500],quality=86,method=2,loop=0)
