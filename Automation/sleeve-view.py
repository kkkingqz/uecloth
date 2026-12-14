"""Draw a comparison directly from recorded 3D coordinates using the host Pillow."""
import ctypes as ct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import sys, csv
out = Path(sys.argv[1]).resolve()
mode = sys.argv[2] if len(sys.argv)>2 else 'still'
tags = sys.argv[3:] or ['close-max','close-dense','loose-max','loose-elastic']
assert len(tags)==4
assert mode in ('still','reverse','motion')
engine = ct.CDLL(str(out/'view.so'))
engine.render.argtypes = [ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
engine.render.restype = None
data=[(out/(t+'.f32')).read_bytes() for t in tags]
assert all(len(x)==356*14400 for x in data)
trials={c['name']:c for c in csv.DictReader((out/'trials.csv').open())}
font='/usr/share/fonts/truetype/dejavu/DejaVuSans'
body=ImageFont.truetype(font+'.ttf',16)
title=ImageFont.truetype(font+'-Bold.ttf',22)
label=ImageFont.truetype(font+'-Bold.ttf',17)
W,H=510,326
buf=ct.create_string_buffer(W*H*3*4)
def panel(frame):
    image=Image.new('RGB',(2*W+42,2*H+194),'#0c1420')
    draw=ImageDraw.Draw(image)
    draw.text((20,14),'TRP   /   ANNY     •     Сгибание локтя',fill='#f4f8ff',font=title)
    draw.text((2*W+20,19),f'CHAOS CLOTH     {((frame-60)/60):.2f} с'.replace('.',','),anchor='ra',font=body,fill='#80e4d4')
    for i,tag in enumerate(tags):
        meta=trials[tag]
        start=frame*14400
        engine.render(data[i][start:start+14400],buf,2*W,2*H,int(mode=='reverse'))
        picture=Image.frombytes('RGB',(2*W,2*H),buf.raw).resize((W,H),Image.Resampling.LANCZOS)
        x,y=14+i%2*(W+14),58+i//2*(H+50)
        image.paste(picture,(x,y+34))
        name='Облегающий' if meta['fit']=='close' else 'Свободный'
        draw.text((x+5,y+3),name,font=label,fill='#edf3fa')
        draw.text((x+W-5,y+4),f"Жёсткость  {float(meta['stretch']):.3f}".replace('.',','),anchor='ra',font=body,fill='#ffbb70')
    draw.text((20,2*H+159),'Запись расчёта UE 5.9     /     Оранжевые полосы отмечают края рукава',fill='#acbed0',font=body)
    return image
if mode=='motion':
    frames=[panel(t) for t in range(60,356,3)]
    frames[0].save(out/'motion.webp',save_all=True,append_images=frames[1:],duration=50,loop=0,quality=86,method=3)
else:
    panel(150).save(out/(mode+'.png'))
    if mode=='still': panel(60).save(out/'start.png')
