"""Draw the 3D fit models with the same clothing, hairstyle, camera and lighting."""
from pathlib import Path
from functools import lru_cache
import swimwear
import ctypes as ct
import json
import sys
import numpy as np
# The system package provides Pillow on the project host.
sys.path.append('/usr/lib/python3/dist-packages')
from PIL import Image, ImageDraw, ImageFont

root=Path(sys.argv[1]).resolve()
top=np.load(root/'topology.npz')
meshes=json.loads((root/'profiles.json').read_text())
lib=ct.CDLL(str(root/'studio.so'))
lib.studio.argtypes=[ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_int,ct.c_void_p]+[ct.c_float]*4+[ct.c_int]*2+[ct.c_void_p]
lib.studio.restype=None
bg='#edf2f4'
dark='#182c40'
accent='#087578'
muted='#496274'
def font(pt,bold=False):
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',pt)

@lru_cache(maxsize=5)
def dressed(letter):
    data=np.load(root/(letter+'.npz'))
    labels=list(top['labels'])
    idx,w=top['indices'],top['weights']
    arm=(((idx>=48)&(idx<=71)|(idx>=74)&(idx<=97))*w).sum(1)
    eye_bones=[labels.index(l) for l in ('eye.L','eye.R')]
    eyes=(np.isin(idx,eye_bones)*w).sum(1)>.9
    pts=np.column_stack([data['vertices_cm'],arm,eyes])
    pts,tris=swimwear.surface(pts,top['faces'].astype(int),data,labels)
    tris[tris[:,3]!=0,3]+=3
    tris[(pts[tris[:,:3],4]>.9).all(1),3]=2
    return pts,tris

def build(letter,lower):
    data=np.load(root/(letter+'.npz'))
    raw=data['vertices_cm']
    heads=data['bone_heads_cm']
    joint=lambda name:heads[list(top['labels']).index(name)]
    eye=joint('eye.L')
    scale=(raw[:,2].max()-eye[2])/10.87
    ground=raw[:,2].min()
    shoulder=joint('upperarm01.L')
    shape=np.array([*eye,scale],'<f4')
    points,tris=dressed(letter)
    arm=points[:,3]
    tex=points[:,:3]
    pos=tex.copy()
    x=tex[:,0]
    def fade(x): return np.clip(x,0,1)
    # Rotate the arm about its shoulder only for the front and back sheets.
    angle=np.radians(lower)*np.sign(x)
    dp=pos-shoulder
    dp[:,0]=pos[:,0]-np.sign(x)*shoulder[0]
    c,s=np.cos(angle),np.sin(angle)
    pos[:,0]+=arm*((c-1)*dp[:,0]+s*dp[:,2])
    pos[:,2]+=arm*(-s*dp[:,0]+(c-1)*dp[:,2])
    verts=np.column_stack([pos,tex])
    # Same swept hair cap and gathered bun on every profile.
    def append_grid(points):
        nonlocal verts,tris
        n,m=points.shape[:2]
        a=np.arange((n-1)*m).reshape(n-1,m)+len(verts)
        b=np.roll(a,-1,axis=1)
        ids=np.stack([a,b,b+m,a,b+m,a+m],axis=-1).reshape(-1,3)
        tris=np.concatenate([tris,np.column_stack([ids,np.full(len(ids),3)])])
        q=points.reshape(-1,3)*scale+[0,eye[1],eye[2]]
        verts=np.concatenate([verts,np.column_stack([q,q])])
    u=np.arange(96)[None,:]*2*np.pi/96
    v=np.linspace(0,1,33)[:,None]
    rim=np.interp(np.cos(u),[-1,-.35,0,.28,.5,.78,1],[-6.7,-5.2,-.6,1.1,3.8,5.2,5.7])
    lat=np.arcsin((rim-.55)/11.72)*(1-v)+v*(np.pi/2-.001)
    radius=np.cos(lat)*(.955+.045*np.minimum(v*7,1)+.008*np.cos(u*22+v*6))
    radius*=1-.2*fade(-np.cos(u)*2)*fade(1-v*5)
    append_grid(np.stack([8.32*radius*np.sin(u),7.8-12.05*radius*np.cos(u)+v*.9,.55+11.72*np.sin(lat)],2))
    lat=(v-.5)*(np.pi-.002)
    r=np.cos(lat)*(1+.065*np.sin(u*9+v*6))
    append_grid(np.stack([4.15*r*np.sin(u),15.65-4.05*r*np.cos(u),10.3+4.1*np.sin(lat)+0*u],2))
    verts[:,2]-=ground
    verts=np.ascontiguousarray(verts,dtype='<f4')
    tris=np.ascontiguousarray(tris,dtype='<i4')
    return verts,tris,shape

def render(model,angle,width,height,px,shift=0):
    v,f,shape=model
    w,h=width*2,height*2
    theta=np.radians(angle)
    projected=width/2+px*(v[:,0]*np.cos(theta)+v[:,1]*np.sin(theta)+shift)
    assert projected.min()>1 and projected.max()<width-1 and px*v[:,2].max()<height-22
    pixels=ct.create_string_buffer(w*h*3)
    lib.studio(v.ctypes.data,len(v),f.ctypes.data,len(f),shape.ctypes.data,np.radians(angle),
               px*2,w/2+shift*px*2,h-44,w,h,pixels)
    return Image.frombytes('RGB',(w,h),pixels.raw).resize((width,height),Image.Resampling.LANCZOS)

def caption(image,heading,detail):
    draw=ImageDraw.Draw(image)
    draw.rectangle([0,0,image.width,102],fill=dark)
    draw.rectangle([0,0,10,102],fill='#47c7b9')
    draw.text((36,18),heading,fill='white',font=font(32,True))
    draw.text((38,63),detail,fill='#bbd1da',font=font(19))

def numbers(k):
    m=meshes[k]['measures_cm']
    return [f"{m[field]:.1f}".replace('.',',') for field in ('bust','waist','hips','arm')]
def comparison(angle,name,title):
    W,H=406,865
    canvas=Image.new('RGB',(5*W,H+278),bg)
    caption(canvas,'ANNY     /     Женская фигура, 25 лет     •     '+title,
            'Пять вариантов для примерки одежды     /     Общий масштаб     /     Мерки в сантиметрах')
    for i,k in enumerate(meshes):
        model=build(k,17 if angle!=90 else 0)
        im=render(model,angle,W,H,4.4,10 if angle==90 else 0)
        canvas.paste(im,(i*W,104))
        draw=ImageDraw.Draw(canvas)
        m=meshes[k]
        x=i*W
        y=H+115
        if i: draw.line((x,125,x,y+136),fill='#cedce1')
        draw.rounded_rectangle((x+22,y,x+70,y+47),radius=12,fill=accent)
        draw.text((x+46,y+22),k,anchor='mm',fill='white',font=font(27,True))
        draw.text((x+82,y+1),m['description'],fill=dark,font=font(22,True))
        draw.text((x+83,y+30),f"Рост {m['measures_cm']['height']:.0f} см",font=font(19),fill=muted)
        for j,(label,val) in enumerate(zip(['Грудь','Талия','Бёдра','Плечо'],numbers(k))):
            xx=x+54+j*98
            draw.text((xx,y+78),label,anchor='mm',font=font(18),fill=muted)
            draw.text((xx,y+112),val,anchor='mm',font=font(24,True),fill=dark)
    canvas.save(root/(name+'.png'))

def sheet(k):
    m=meshes[k]
    canvas=Image.new('RGB',(2100,1430),bg)
    caption(canvas,f"ANNY     /     {k}     {m['description']}     •     25 лет",
            f"Рост {m['measures_cm']['height']:.0f} см     /     Обхваты в см     •     "+'      '.join(l+' '+n for l,n in zip(['грудь','талия','бёдра','плечо'],numbers(k))))
    x=0
    for angle,width,label,offset in [(0,590,'Спереди',0),(38,565,'В три четверти',13),(90,355,'В профиль',13),(180,590,'Сзади',0)]:
        im=render(build(k,0 if angle==90 else 17),angle,width,1250,6.4,offset)
        canvas.paste(im,(x,105))
        ImageDraw.Draw(canvas).text((x+width/2,1386),label,font=font(25),anchor='mm',fill=muted)
        x+=width
    canvas.save(root/(k+'.png'))

comparison(0,'front','Вид спереди')
for k in meshes: sheet(k)
comparison(90,'side','Профиль')
comparison(180,'back','Вид сзади')
