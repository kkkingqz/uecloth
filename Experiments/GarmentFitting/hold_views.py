"""Orthographic depth-buffer plots of the actual joined cloth. No smoothing."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

source,dest=map(Path,sys.argv[1:])
ink='#173044'
sub='#435e6d'
bg='#edf2f4'


def render(mesh,angle,rect,scale,center):
    x,y,w,h=rect
    co=mesh['vertices_m']*1000
    theta=np.deg2rad(angle)
    a,b=np.cos(theta),np.sin(theta)
    view=co@np.array([[a,0,b],[b,0,-a],[0,-1,0]])
    view[:,:2]=(view[:,:2]-center)*(scale*2)+[w,h]
    u,v,t=view[mesh['tri']].transpose(1,0,2)
    e,f=v-u,t-u
    normal=np.cross(e/[2*scale,2*scale,1],f/[2*scale,2*scale,1])
    normal/=np.linalg.norm(normal,axis=1)[:,None]
    normal[normal[:,2]<0]*=-1
    lum=np.clip(.43+.59*(normal@[-.42,-.65,.63]),.28,1)
    colors=np.array([49,143,168])*lum[:,None]+np.array([20,27,31])
    if angle==180:
        colors=np.array([67,105,167])*lum[:,None]+np.array([25,30,38])
    img=np.full((2*h,2*w,3),[237,242,244],dtype='uint8')
    depth=np.full((2*h,2*w),-np.inf)
    for p,i,j,c in zip(u,e,f,colors):
        lo,hi=np.array([p,p+i,p+j])[:,:2].min(0),np.array([p,p+i,p+j])[:,:2].max(0)
        x0,y0=np.maximum(np.floor(lo).astype(int),0)
        x1,y1=np.minimum(np.ceil(hi).astype(int),[w*2,h*2])
        det=i[0]*j[1]-i[1]*j[0]
        if x0>=x1 or y0>=y1 or abs(det)<1e-10:
            continue
        dy=np.arange(y0,y1)[:,None]+.5-p[1]
        dx=np.arange(x0,x1)+.5-p[0]
        k=(dx*j[1]-dy*j[0])/det
        l=(dy*i[0]-dx*i[1])/det
        z=p[2]+i[2]*k+j[2]*l
        d=depth[y0:y1,x0:x1]
        take=(k>=0)&(l>=0)&(k+l<=1)&(z>d)
        d[take]=z[take]
        img[y0:y1,x0:x1][take]=c
    page.paste(Image.fromarray(img).resize((w,h),Image.Resampling.LANCZOS),(x,y))


def label(x,y,value,size=19,color=ink,bold=False):
    name='DejaVuSans'+('-Bold' if bold else '')+'.ttf'
    draw.text((x,y),value,font=ImageFont.truetype(name,size),fill=color)


page=Image.new('RGB',(1800,1470),'white')
draw=ImageDraw.Draw(page)
label(36,20,'Teagan   /   Посадка на Anny A',35,bold=True)
label(36,73,'Кадр 420    ·    статичная поза    ·    швы сведены    ·    освещение по граням без сглаживания',22,sub)
for col,size in enumerate((30,32,34)):
    x=34+col*584
    label(x,126,f'Профиль {size}',25,bold=True)
    for row,(mode,angle,text) in enumerate([('continuous',0,'Спереди   ·   18 мм'),('fine',0,'Спереди   ·   14 мм'),
                                           ('continuous',180,'Сзади   ·   18 мм')]):
        y=178+row*332
        label(x,y,text,19,sub)
        mesh=np.load(source/f'{size}_{mode}_420.npz')
        render(mesh,angle,(x,y+30,560,284),.505,(0,-345))
    label(x,1176,'Рукав сбоку   ·   18 мм      /      14 мм',19,sub)
    for j,mode in enumerate(('continuous','fine')):
        mesh=np.load(source/f'{size}_{mode}_420.npz')
        render(mesh,62,(x+j*282,1208,278,235),.71,(66,-314))
page.save(dest)
