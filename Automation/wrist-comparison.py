"""Display the actual last sleeve rows in a shared local frame for each pose."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont

base,out=map(Path,sys.argv[1:])
font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',17)
def unit(x):
    return x/np.maximum(1e-9,np.linalg.norm(x,axis=-1,keepdims=True))
def image(body):
    size=334
    sheet=Image.new('RGB',(3*size,3*size+52),'#162332')
    title=ImageDraw.Draw(sheet)
    for j,label in enumerate(['Резкая граница','Переход 5 см','Переход 10 см']):
        title.text((j*size+14,17),label,font=font,fill='#f5c696')
    ref=base/f'Carry-{body}-100-sport'
    g=np.load(ref/'shirt.npz')
    rows=[g['weld'][g['L_'+part]][-17:] for part in ('front','back')]
    ids=np.unique(rows)
    triangles=g['faces'][np.isin(g['faces'],ids).all(1)]
    def read(name):
        return np.memmap(base/f'{name}-{body}-100-sport'/'belt.raw','<f4','r').reshape(721,-1,3)[:,13348:]
    data=list(map(read,['Wrist0','Wrist2.5','Carry']))
    for i,frame in enumerate([90,540,630]):
        start,end=[data[2][frame,np.unique([a[k] for a in rows])].mean(0) for k in (0,-1)]
        x=unit(end-start)
        y=unit(np.cross(x,[.2,.6,1]))
        z=np.cross(y,x)
        for j,trace in enumerate(data):
            tile=Image.new('RGB',(size,size),'#1a2b39')
            draw=ImageDraw.Draw(tile)
            a,b,c=(trace[frame,triangles]-((start+end)*.5)).transpose(1,0,2)
            normal=unit(np.cross(b-a,c-a))
            shade=.30+.68*np.abs(normal@unit(y+.68*z-.4*x))
            faces=np.stack([a,b,c],1)
            coords=faces@np.stack([x,-z],1)*16.5+size*.5
            for k in np.argsort(faces.mean(1)@y):
                color=tuple((np.array([58,212,203])*shade[k]).astype(int))
                draw.polygon([tuple(v) for v in coords[k]],fill=color)
            draw.text((10,8),f'{body}   /   {frame}',font=font,fill='white')
            sheet.paste(tile,(j*size,i*size+52))
    sheet.save(out/f'Wrist-{body}.png')
for body in 'ABD':image(body)
