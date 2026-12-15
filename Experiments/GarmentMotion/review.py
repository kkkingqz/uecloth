"""Technical playback of the recorded geometry, with a measured side view of the arm."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image,ImageDraw
from route import route,unit,points,norm
run,cache,library,base,out=map(Path,sys.argv[1:6])
track=sys.argv[6]
out=out/track
out.mkdir()
sys.path.insert(0,str(Path('Experiments/StockCloth').resolve()))
sys.argv=['views',str(base/track),str(base/track),str(library),str(out)]
import views as v
v.phases.update(path0='Сначала сгиб',path1='Сначала наклон')
cases=['loose','tight','long','guide']
names=['Teagan 34','Teagan 30','Лента 270 мм','Лента 240 мм']
navy='#153148'
red='#b24014'
green='#006a67'
def saved(p,f):
    return np.memmap(p/f,'f','r').reshape(721,-1,3)
def get(k):
    d=run/(track+'_'+k)
    source=Path((cache/'sources.txt').read_text().splitlines()[int(k=='tight')])
    g=np.load(source/('30.npz' if k=='tight' else '34.npz'))
    m=np.fromfile(d/'bones.bin','f').reshape(721,-1,3,4)
    stats=np.genfromtxt(d/'motion.csv',names=True,delimiter=',')[:721]
    tri=np.ascontiguousarray(g['tri'],'i')
    uv=np.ascontiguousarray(g['uv'][g['panels']],'f')
    cloth=saved(d,'trace_1.bin')
    skin=saved(d,'body_1.bin')
    p=points(v.sk,m)
    tape=route(p,stats['takeup_mm'],stats['indent_mm']) if k in ('long','guide') else None
    return m,stats,tri,uv,cloth,skin,p,tape
data={k:get(k) for k in cases}
labels=v.sk['labels'][v.sk['bi'][:,0]]
arm=np.array([s.endswith('.L') and s.startswith(('upperarm','lowerarm','wrist','metacarpal','finger')) for s in labels])
arm_skin=np.ascontiguousarray(v.faces[arm[v.faces].any(1)],'i')
zoom=61
sleeves={}
for k in cases:
    src=Path((cache/'sources.txt').read_text().splitlines()[int(k=='tight')])
    counts=np.load(src/('30.npz' if k=='tight' else '34.npz'))['parts'][:,1]
    sleeves[k]=slice(sum(counts[:2]),sum(counts[:3]))
ref=points(v.sk,np.fromfile(run/(track+'_bare')/'bones.bin','f').reshape(721,-1,3,4))
def band(line,normal):
    # Show the routing channel. Slack is stored at the end, not rendered as an elastic band.
    n=len(line)
    center=line
    side=np.cross(unit(np.gradient(center,axis=0)),normal)
    vertices=np.concatenate([center[:,None]+u*normal+w*side[:,None] for u,w in [(-.7,-.23),(.7,-.23),(.7,.23),(-.7,.23)]],axis=1)
    pts=np.ascontiguousarray(vertices.reshape(-1,3),'f')
    idx=np.arange((n-1)*4)
    j=idx-idx%4+(idx+1)%4
    tri=np.ascontiguousarray(np.vstack([np.c_[idx,j,idx+4],np.c_[idx+4,j,j+4]]),'i')
    uv=np.full((len(tri),3,2),22.5,'f')
    return pts,tri,uv

def draw(k,i,w,h,center,span,basis,aa):
    m,z,tri,uv,x,y,js,line=data[k]
    items=[(y[i],v.faces,uv,0),(x[i],tri,uv,1)]
    if span==zoom:
        f=sleeves[k]
        items=[(y[i],arm_skin,uv,0),(x[i],tri[f],uv[f],1)]
    if line is not None:
        a,e,b=js[:,i]
        items.append((*band(line[i],unit(np.cross(e-a,b-e))),1))
    width,height=w*aa,h*aa
    pixels=np.full((height,width,3),(233,240,244),'u1')
    depth=np.full((height,width),-np.inf,'f')
    for xyz,f,coords,layer in items:
        q=np.ascontiguousarray((xyz-center)@basis.T,'f')
        v.draw(pixels.ctypes.data,depth.ctypes.data,width,height,width/span,0,0,0,0,len(q),q.ctypes.data,len(f),f.ctypes.data,coords.ctypes.data,layer)
    return Image.fromarray(pixels).resize((w,h),Image.Resampling.LANCZOS)
def frame(i,aa=1):
    sheet=Image.new('RGB',(1640,892),'white')
    d=ImageDraw.Draw(sheet)
    v.text(sheet,20,12,'Ход руки    /    '+v.phases[v.sequence[i]['phase']],26,True)
    v.text(sheet,725,17,'Без одежды   %.1f°'%data['guide'][1]['request'][i],22,True)
    v.text(sheet,1324,17,f'{i/60:.2f} с    ·    кадр {i}',21,True)
    a,e,w=ref[:,i]
    spread=unit(np.cross(e-a,w-e))
    toward=-spread
    up=unit(a-e)
    side=unit(np.cross(up,toward))
    basis=np.stack([side,-toward,up])
    for col,k in enumerate(cases):
        m,z,tri,uv,cloth,body,joints,line=data[k]
        x=20+col*404
        active=z['angle'][i]<z['request'][i]-.01
        tone=red if active else green
        v.text(sheet,x,66,names[col],22,True)
        v.text(sheet,x+288,65,'%.1f°'%z['angle'][i],23,True,tone)
        sheet.paste(draw(k,i,388,248,[m[i,0,0,3],0,38],117,np.eye(3),aa),(x,108))
        center=e-side*12-up*7
        sheet.paste(draw(k,i,388,342,center,zoom,basis,aa),(x,362))
        def project(pt):
            return x+194+((pt-center)@side)*(388/zoom),533-((pt-center)@up)*(388/zoom)
        if line is not None:
            pa,pe,pw=joints[:,i]
            for start,end in [(line[i,0],pe+unit(pa-pe)*8),
                              (line[i,-1],pe+unit(pw-pe)*(8-.1*z['takeup_mm'][i]))]:
                for f in np.arange(0,.85,.18):
                    d.line([project(start+(end-start)*f),project(start+(end-start)*(f+.09))],fill='#a95618',width=2)
                xx,yy=project(start)
                d.ellipse((xx-4,yy-4,xx+4,yy+4),fill='#cf6616')
        for pt,color,r in [(w,navy,9),(joints[2,i],tone,5)]:
            px,py=project(pt)
            d.ellipse([px-r,py-r,px+r,py+r],width=2,outline=color,fill=color if r==5 else None)
        if line is None:
            v.text(sheet,x,716,'Линия ткани   %.1f мм'%z['live_mm'][i],19,True)
            v.text(sheet,x,748,'Сдвиг края   %.1f мм'%z['slide_mm'][i],18)
        else:
            v.text(sheet,x,716,'Запас   %+.1f мм'%z['reserve_mm'][i],19,True,tone)
            v.text(sheet,x,748,'Ход   %.1f мм     Вкладка   %.1f мм'%(z['takeup_mm'][i],z['indent_mm'][i]),17)
        d.line((x,799,x+385,799),fill='#d9e4e9',width=7)
        d.line((x,799,x+385*z['angle'][i]/68,799),fill=tone,width=7)
        px=x+385*z['request'][i]/68
        d.line((px,789,px,809),fill=navy,width=3)
    v.text(sheet,20,837,'Кольцо — запястье без одежды     •     Точка — полученная поза     •     Угол от начальной позы     •     Жёлтый канал — путь ленты',19,True)
    return sheet
def details(k,i):
    m,z,tri,uv,cloth,body,joints,line=data[k]
    v.body=body
    v.poses=m
    v.modes[k]=names[cases.index(k)]
    v.assets=lambda s,mode:(tri,uv,cloth)
    v.detail(30 if k=='tight' else 34,k,i)
for i in ([300,360,435,480] if track=='common' else [20,40,140,160]):
    frame(i,2).save(out/f'compare_{i}.png')
    for k in ['loose','tight','guide']:details(k,i)
for name,frames,durations in [('motion',range(0,721,4),[67,67,66]*60+[500]),
    ('slow',range(420,451) if track=='common' else range(0,81),[120]*30+[500] if track=='common' else [80]*80+[500])]:
    ims=(frame(i) for i in frames)
    next(ims).save(out/(name+'.webp'),save_all=True,append_images=ims,duration=durations,quality=84,method=2,loop=0)
