"""Render recorded UE shirt meshes at matching times and plot the measured waist section."""
from pathlib import Path
import sys,csv,ctypes as ct
import numpy as np
from PIL import Image
root,old=map(Path,sys.argv[1:])
dst=root/'Review'
dst.mkdir(exist_ok=True)
fn=ct.CDLL(str(root/'plate.so')).draw
fn.argtypes=[ct.c_int]*5+[ct.c_void_p]*4
fn.restype=None
def render(path,t,filename):
    g=np.load(path/'shirt.npz')
    uv=np.ascontiguousarray(g['flat'][g['tri']],float)
    np.testing.assert_array_equal(g['weld'][g['tri']],g['faces'])
    body=np.fromfile(path/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
    ids=np.ascontiguousarray(np.vstack((body,g['faces']+13348)),'<i4')
    xyz=np.ascontiguousarray(np.memmap(path/'belt.raw','<f4','r').reshape(-1,18608,3)[t],float)
    w,h,a=1240,820,2
    rgb=np.full((h*a,w*a,3),(26,42,56),dtype='u1')
    fn(w*a,h*a,len(xyz),len(ids),len(body),xyz.ctypes.data,ids.ctypes.data,uv.ctypes.data,rgb.ctypes.data)
    Image.fromarray(np.rint(rgb.reshape(h,a,w,a,3).mean((1,3))).astype('u1')).save(dst/filename)
def profile():
    base=Path((root/'waist.path').read_text().strip())
    def read(mode):
        a=np.memmap(base/f'waist_645_{mode}_1_0.raw','<f4','r').reshape(1200,18,64,3)[719,:13]
        return np.linalg.norm(10*a[:,:,:2]-[2.3,4.1],axis=2)
    ref,t1,t2=map(read,[0,1,2])
    col=np.unravel_index((ref-t2).argmax(),ref.shape)[1]
    def line(y,color):
        pts=' '.join(f'{410+i*6},{141-v*10}' for i,v in zip(range(-60,61,10),y[:,col]-ref[:,col]))
        return f'<polyline points="{pts}" stroke="{color}" stroke-width="3" fill="none"/>'
    axes=''.join(f'<path d="M50 {141-y*10}h720" stroke="#364c5a"/><text x="6" y="{147-y*10}">{y}</text>' for y in (2,0,-2,-4,-6,-8,-10))
    axisx=''.join(f'<text text-anchor="middle" x="{410+i*6}" y="268">{i}</text>' for i in range(-60,61,20))
    return f"""<svg viewBox="0 0 820 300" fill="#d9e5ee" font-size="15">
    <rect fill="#254350" x="290" width="240" y="98" height="148"/>
    <text x="6" y="26">Радиальное смещение кожи, мм</text>
    <text x="6" y="57" fill="#fccc81">T1 · вдавливание</text>
    <text x="250" y="57" fill="#72e0cc">T2 · с подъёмом краёв</text>
    <text x="314" y="89">Исходная ширина пояса</text>
    {axes}{axisx}{line(t1,'#fccc81')}{line(t2,'#72e0cc')}
    <text x="410" text-anchor="middle" y="294">Высота относительно талии, мм</text></svg>"""
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TRP · Anny A · Посадка</title><style>
body{background:#101c27;color:#e9f3fb;font:17px/1.48 system-ui;max-width:1560px;margin:auto;padding:2rem}
h2{margin:2em 0 .4em}h3{color:#80e1ce;margin:0 0 8px}p{max-width:84ch;color:#bad0df}a{color:#92dbff}
section{display:grid;gap:20px;grid-template-columns:repeat(auto-fit,minmax(min(100%,395px),1fr))}
article{padding:14px;background:#192b3a}img{width:100%}svg{max-width:960px;width:100%}
</style><h1>Anny A · Кофта под собственным весом</h1>
<p><a href="Anny-A-Live.html">Открыть сравнение сгибания руки</a>　·　<a href="#belt">Перейти к поясу</a></p>
<p>Расчётная сетка Chaos без визуальной коррекции. Сетка рисунка через 4 см на выкройке. Нажмите на снимок для увеличения. Число пар относится к самопересечениям ткани за весь показанный прогон. Смещение низа измерено по переднему краю после посадки.</p>"""
labels={'Previous':'Исходная кофта','Control':'Повтор контроля','Sleeve':'Усилены рукава','Both':'Усилены рукава и корпус','Torso':'Усилен корпус','Short':'Рукава короче на 4 см','Open':'Выход шире на 4 см','Wrist':'Жёсткий край','Shoulder':'Опора на плечах'}
rows=list(csv.DictReader((root/'shirts.csv').open()))
for size,t in [(100,390),(116,390),(100,210)]:
    title='80 см' if size==100 else '92,8 см'
    html+=f'<h2>{title} · {(t-90)//60} с под полным весом</h2><section>'
    for key in (['Previous','Sleeve','Both'] if t==390 else ['Control','Sleeve','Torso','Wrist','Shoulder','Short','Open']):
        mode=key if key=='Previous' else key+'-'+str(t-90)
        row=next((r for r in rows if r['mode']==mode and int(r['width'])==size and int(r['requested'])==t),None)
        if not row or row['stop']=='1':
            html+=f'<article><h3>{labels[key]}</h3>Нет полного прогона</article>'
            continue
        file=old/'ContactExtra.path' if key=='Previous' else root/f'{key}-{size}-{t-90}.path'
        case=Path(file.read_text().strip())/f'Hold-A-{size}-sport'
        name=f'{key}-{size}-{t}.png'
        render(case,t,name)
        html+=f"""<article><h3>{labels[key]}</h3><a href="{name}"><img src="{name}" alt="{labels[key]}"></a>
        {int(row['pairs']):,} пар · низ опустился на {float(row['hem_drop_mm']):.0f} мм</article>""".replace(',',' ')
    html+='</section>'
html+='''<h2 id="belt">Пояс 64,5 см · профиль через 3 с</h2>
<p>Отдельный опыт без гравитации. Показано сечение в месте наибольшего вдавливания T2. Обе линии измерены относительно жёсткой поверхности на тех же высотах. Положительные значения соответствуют подъёму кожи. Совпадающие участки линий перекрываются.</p>'''
(dst/'index.html').write_text(html+profile()+'</html>')
