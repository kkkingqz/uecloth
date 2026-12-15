"""Static comparison for the owner. No interpolation of rendered images."""
from pathlib import Path
import ctypes as ct
import csv,sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont

fixed,run,fall,summary,d=map(Path,sys.argv[1:])
draw=ct.CDLL(str(d.resolve()/'raster.so')).draw
P=ct.c_void_p
draw.argtypes=[P,P,ct.c_int,ct.c_int]+[ct.c_float]*5+[ct.c_int,P,ct.c_int,P,P,ct.c_int]
draw.restype=None
out=d/'review'
out.mkdir()
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
cases=read(fixed/'inputs.csv')
results={(r['case'],r['option'],r['mode']):r for r in read(summary/'geometry.csv')}
starts={(r['case'],r['mode']):r for r in read(summary/'starts.csv')}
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
def sheet(row):
    key=row['garment']+row['size']
    name=key+'_'+row['id']
    av=Path(row['avatar'])
    top=np.load(av/'topology.npz')
    body=np.load(av/'A.npz')
    joints=dict(zip(top['labels'],body['bone_heads_cm']))
    v=np.ascontiguousarray(body['vertices_cm'],'f')
    f=np.ascontiguousarray(top['faces'],'i')
    g=np.load(fixed/(key+'.npz'))
    t=np.ascontiguousarray(g['tri'],'i')
    uv=np.ascontiguousarray(g['uv'][g['panels']],'f')
    valid=starts.get((name,'bounded'))
    opt=valid['option'] if valid else 'held44'
    src=run if opt=='held44' else fall/opt
    modes=['search','open']+(['bounded'] if valid else [])
    w=630
    img=Image.new('RGB',(18+len(modes)*(w+18),1462),'#ffffff')
    pen=ImageDraw.Draw(img)
    def label(x,y,text,size=20,bold=False,color='#193651',limit=w):
        font=ImageFont.truetype('DejaVuSans'+('-Bold' if bold else '')+'.ttf',size)
        assert pen.textlength(text,font=font)<=limit,(text,limit)
        pen.text((x,y),text,font=font,fill=color)
    title=f"Anny {row['id']}    /    {row['garment'].title()} {row['size']}    /    {int(opt[-2:])/10:g} мм"
    label(18,11,title,28,True,limit=900)
    label(18,51,'8.2    •    До отпускания ткани    /    '+('старт найден' if valid else 'допустимый старт не найден'),19,limit=900)
    for i,mode in enumerate(modes):
        left=18+(w+18)*i
        r=results[name,opt,mode]
        if mode=='bounded':
            x=np.load(valid['position_file'])['welded_m']*100
        else:
            x=np.load(src/name/(mode+'_1.npy'))
        x=np.ascontiguousarray(x,'f')
        caption=['Поиск','Полная тяга','Ограниченное раскрытие'][i]
        status='допустимо' if r['ok']=='1' else 'отказ'
        label(left,93,caption+'   ·   '+status,22,True,'#047763' if r['ok']=='1' else '#ae4129')
        label(left,128,f"Пик {float(r['peak'])*100:.3f}%    /    тело {r['body']}    /    ткань {r['self_pairs']}    /    тяга {float(r['f'])*100:.1f}%",18)
        def tile(dx,y,width,height,span,focus,az,el,text):
            img.paste(view(v,f,x,t,uv,width,height,span,focus,az,el),(left+dx,y))
            label(left+dx+7,y+height+2,text,17)
        tile(0,165,w,420,126,[0,0,37],0,0,'Спереди')
        tile(0,620,w,386,126,[0,0,37],180,0,'Сзади')
        tile(0,1040,310,170,40,joints['neck01']-[0,0,3],12,19,'Горловина')
        tile(320,1040,310,170,31,joints['wrist.L'],35,0,'Левая манжета')
        tile(0,1244,200,184,26,joints['lowerarm01.L'],125,5,'Локоть')
        tile(211,1244,200,184,28,joints['upperarm01.L']-[0,0,5],32,0,'Пройма')
        tile(422,1244,208,184,46,[0,0,12],25,0,'Нижний край')
    img.save(out/(name+'.png'),compress_level=2)
    print(name,flush=True)
for row in cases:sheet(row)
