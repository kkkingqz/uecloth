"""Draw the 3D fit models with the same clothing, hairstyle, camera and lighting."""
from pathlib import Path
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

def build(letter,lower):
    data=np.load(root/(letter+'.npz'))
    raw=data['vertices_cm']
    idx=top['indices']
    faces=top['faces'].astype(int)
    heads=data['bone_heads_cm']
    joint=lambda name:heads[list(top['labels']).index(name)]
    eye=joint('eye.L')
    scale=(raw[:,2].max()-eye[2])/10.87
    ground=raw[:,2].min()
    waist=float(data['waist_z'])
    shoulder=joint('upperarm01.L')
    shape=np.array([*eye,scale,waist,joint('neck01')[2],joint('foot.L')[2],shoulder[0]],'<f4')
    arm=(((idx>=48)&(idx<=71)|(idx>=74)&(idx<=97))*top['weights']).sum(1)
    # Over the outfit, bridge fine anatomical detail on a separate display copy.
    x,y,z=raw.T
    def fade(x): return np.clip(x,0,1)
    mask=fade((shoulder[2]-z)/6)*fade(1-arm*3)
    mask*=np.maximum(fade((z-waist)/7),fade((waist-z+4)/6)*fade((z-joint('upperleg01.L')[2]+16)/7))
    pos=raw.copy()
    i,j=np.concatenate([faces[:,(0,1)],faces[:,(1,2)],faces[:,(2,0)]]).T
    degree=np.maximum(1,np.bincount(i,minlength=len(pos)))[:,None]
    for _ in range(6):
        total=np.zeros_like(pos)
        np.add.at(total,i,pos[j])
        pos+=mask[:,None]*.45*(total/degree-pos)
    # A fitted top spans small hollows. Round its front over a 2.3 cm neighbourhood.
    dz=np.abs(z-float(data['bust_z']))
    sel=np.flatnonzero((arm<.1)&(np.abs(x)<15)&(dz<11)&(y<-5))
    xz=pos[sel][:,[0,2]]
    weights=np.exp(-np.sum((xz[:,None]-xz)**2,2)/(2*2.3**2))
    smooth=weights@pos[sel,1]/weights.sum(1)
    falloff=fade((11-dz[sel])/5)*fade((15-abs(x[sel]))/5)*fade((-y[sel]-5)/5)
    pos[sel,1]+=falloff*np.clip(smooth-pos[sel,1],-1.2,.65)
    for _ in range(10):
        mean_y=np.bincount(i,weights=pos[j,1],minlength=len(pos))/degree[:,0]
        pos[sel,1]+=falloff*.45*(mean_y[sel]-pos[sel,1])
    tex=pos.copy()
    # Rotate the arm about its shoulder only for the front and back sheets.
    angle=np.radians(lower)*np.sign(x)
    dp=pos-shoulder
    dp[:,0]=pos[:,0]-np.sign(x)*shoulder[0]
    c,s=np.cos(angle),np.sin(angle)
    pos[:,0]+=arm*((c-1)*dp[:,0]+s*dp[:,2])
    pos[:,2]+=arm*(-s*dp[:,0]+(c-1)*dp[:,2])
    verts=np.column_stack([pos,tex,arm])
    eye_bones=[list(top['labels']).index(l) for l in ('eye.L','eye.R')]
    eyes=(np.isin(idx,eye_bones)*top['weights']).sum(1)>.9
    mats=np.where(eyes[faces].all(1),2,0)
    assert mats.sum()>0
    tris=np.column_stack([faces,mats])

    # Same swept hair cap and gathered bun on every profile.
    def append_grid(points):
        nonlocal verts,tris
        n,m=points.shape[:2]
        a=np.arange((n-1)*m).reshape(n-1,m)+len(verts)
        b=np.roll(a,-1,axis=1)
        ids=np.stack([a,b,b+m,a,b+m,a+m],axis=-1).reshape(-1,3)
        tris=np.concatenate([tris,np.column_stack([ids,np.full(len(ids),3)])])
        q=points.reshape(-1,3)*scale+[0,eye[1],eye[2]]
        verts=np.concatenate([verts,np.column_stack([q,q,np.zeros(len(q))])])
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
