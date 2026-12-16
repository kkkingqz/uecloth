"""Planar cuts of the recorded triangles, without contour fitting."""
import sys,csv,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from analyze import load,skin,unit,trace
main,depth,out=map(Path,sys.argv[1:4])
out.mkdir(exist_ok=True)

def lines(x,t,center,axis,horizontal):
    dist=(x-center)@axis
    inside=dist[t]>=0
    selected=t[inside.any(1)&~inside.all(1)]
    edge=np.stack([selected,np.roll(selected,-1,1)],axis=2)
    ij=edge[(dist[edge[:,:,0]]>=0)!=(dist[edge[:,:,1]]>=0)]
    i,j=ij.T
    cuts=x[i]+(x[j]-x[i])*(dist[i]/(dist[i]-dist[j]))[:,None]
    return ((cuts-center)@np.array([horizontal,np.cross(axis,horizontal)]).T).reshape(-1,2,2)

def section(r):
    key=r['case']+'_bounded'
    g=load(main,key,r)
    joints=g['joints']
    j,k,w=[joints[name+'.L'] for name in ['upperarm01','lowerarm01','wrist']]
    axis=unit(k-j)
    forearm=unit(w-k)
    right=np.array([1.,0.,0.])
    up=np.array([0.,0.,1.])
    bust=float(np.load(Path(r['avatar'])/'A.npz')['bust_z'])
    rows=[('Грудь',np.array([0.,-3.,bust]),up,right,39),
          ('Плечо слева',.5*(j+k),axis,unit(np.cross(axis,up)),17),
          ('Кисть слева',w+1.5*forearm,forearm,unit(np.cross(forearm,up)),14)]
    sheet=Image.new('RGB',(1992,1516),'white')
    pen=ImageDraw.Draw(sheet)
    def label(x,y,s,size=21,b=False,color='#193651',limit=1900):
        font=ImageFont.truetype('DejaVuSans'+('-Bold' if b else '')+'.ttf',size)
        assert pen.textlength(s,font=font)<limit
        pen.text((x,y),s,font=font,fill=color)
    label(22,12,f"Anny {r['id']}    /    {r['garment'].title()} {r['size']}    /    Поперечные сечения",32,True)
    label(22,64,'8.3    •    Раскрытый старт, повтор 1, кадр 330. Пик вдавливания указан по всему телу. Масштаб одинаков в каждой строке.')
    for i,(color,desc) in enumerate([('#8192a3','Исходная поверхность'),('#ce580f','Сжатая кожа'),('#068488','Ткань')]):
        x=23+397*i
        pen.line((x,122,x+43,122),fill=color,width=5)
        label(x+53,109,desc)
    for m,caption in enumerate(['Жёсткое тело','Исходная глубина','Только лимит ×2','Глубина и отклик ×2']):
        label_key=f'{key}_{m}_1'
        x,z=trace(main if m==1 else depth,key,m,label_key)
        left=18+m*492
        label(left,162,caption,25,True,limit=470)
        label(left,199,f"Пик {10*z[-1].max(initial=0):.2f} мм",21,limit=470)
        for h,(title,center,axis,hor,width) in enumerate(rows):
            top=245+h*422
            tile=Image.new('RGB',(952,800),'#f1f5f8')
            draw=ImageDraw.Draw(tile)
            shapes=[(g['body'],g['faces'],'#8192a3',10,False),
                    (skin(g,z[-1]),g['faces'],'#ce580f',6,True),
                    (x[-1],g['tri'],'#068488',7,False)]
            for p,t,c,stroke,moving in shapes:
                if moving and m==0:continue
                for s in lines(p,t,center,axis,hor)*[952/width,-952/width]+[476,405]:
                    draw.line(tuple(s.ravel()),fill=c,width=stroke)
            scale=round(952/width*2)
            draw.line((32,751,32+scale,751),fill='#193651',width=5)
            sheet.paste(tile.resize((476,400),Image.Resampling.LANCZOS),(left,top))
            label(left+16,top+7,title,18,True)
            label(left+22+scale//2,top+364,'2 см',16)
    name=out/(r['case']+'_sections.png')
    sheet.save(name)
    print(name.name,flush=True)
for r in csv.DictReader((depth/'selected.csv').open()):section(r)
