"""Plate of actual UE output geometry. Same camera scale and UV chart per cut."""
import sys,ctypes as ct
import numpy as np
from pathlib import Path
from PIL import Image,ImageFont,ImageDraw
root=Path(sys.argv[1])
fn=ct.CDLL(str(root/'plate.so')).draw
fn.argtypes=[ct.c_int]*5+[ct.c_void_p]*4
fn.restype=None
width=sys.argv[2]
def load(mode):
    return Path((root/(mode+'.path')).read_text().strip())/('Hold-A-'+width+'-sport')
p=load('AcceptedExtra')
g=np.load(p/'shirt.npz')
uv=np.ascontiguousarray(g['flat'][g['tri']],float)
np.testing.assert_array_equal(g['weld'][g['tri']],g['faces'])
body=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
indices=np.ascontiguousarray(np.vstack((body,g['faces']+13348)),'<i4')
w,h=760,512
cases=[('ContactExtra',60,'До включения веса'),('ContactExtra',90,'После включения веса'),
       ('AcceptedExtra',390,'5 с · От предыдущей позы ткани'),('ContactExtra',390,'5 с · От поверхности после контакта')]
plate=np.full((h*2+300,2*w+80,3),(18,29,40),dtype='u1')
for i,(mode,t,label) in enumerate(cases):
    case=load(mode)
    if not (case/'belt.raw').exists():raise ValueError('Incomplete trial')
    xyz=np.ascontiguousarray(np.memmap(case/'belt.raw','<f4','r').reshape(391,18608,3)[t],float)
    a=3
    rgb=np.full((h*a,w*a,3),(26,42,56),dtype='u1')
    fn(w*a,h*a,len(xyz),len(indices),len(body),xyz.ctypes.data,indices.ctypes.data,uv.ctypes.data,rgb.ctypes.data)
    r,c=133+i//2*(h+73),25+790*(i%2)
    plate[r:r+h,c:c+w]=np.rint(rgb.reshape(h,a,w,a,3).mean((1,3))).astype('u1')
im=Image.fromarray(plate)
d=ImageDraw.Draw(im)
def text(x,y,msg,size,color='#ecf4f9'):
    d.text((x,y),msg,font=ImageFont.truetype('DejaVuSans.ttf',size),fill=color)
size='80' if width=='100' else '92,8'
text(32,22,'Anny A     /     Кофта '+size+' см     /     Посадка под весом ткани',39)
for i,(_,_,title) in enumerate(cases):
    text(33+i%2*790,85+i//2*(h+73),title,28,'#94e3cc')
text(32,h*2+239,'Расчётная сетка без визуальных поправок. Линии нанесены с шагом 4 см в координатах выкройки.',24,'#adc2d4')
im.save(root/('Shirt-'+width+'.png'))
