"""Compare the same welded panel vertices across rigs with stage-two lighting."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image

track,motions,*single=sys.argv[5:]
motions=Path(motions)
sys.argv=sys.argv[:5]
sys.path.insert(0,str(Path('Experiments/StockCloth').resolve()))
import views as v

base=v.source.parents[1]
v.phases.update(path0='Сначала сгиб',path1='Сначала наклон')
labels=dict(A='A  ·  контроль',D='D  ·  широкие бёдра',F='F  ·  новая фигура')
inputs={}
for label,title in labels.items():
    folder=base/label/track
    sk=np.load(folder/'skeleton.npz')
    assert np.array_equal(sk['faces'],v.faces)
    assert (folder/'scenario.csv').read_bytes()==(v.source/'scenario.csv').read_bytes()
    inputs[label]=(folder,sk,sk['poses'],np.load(folder/'body.npy',mmap_mode='r'))
    v.modes[label]=title
    for size in [32,34]:
        v.runs[size,label]=motions/f'{label}_{track}_{size}_glide_720steps'

def activate(label):
    v.source,v.sk,v.poses,v.body=inputs[label]

def frame(size,i,aa=1):
    sheet=Image.new('RGB',(1500,758),'white')
    v.text(sheet,20,12,f'Teagan {size}   /   {v.phases[v.sequence[i]["phase"]]}   /   {i/60:.2f} с   /   кадр {i}',24,True)
    v.text(sheet,979,18,'Одни лекала    ·    шаг сетки 18 мм    ·    шкала 5 см',17)
    for j,(label,title) in enumerate(labels.items()):
        activate(label)
        x=18+j*492
        dx=v.poses[i,0,0,3]
        v.text(sheet,x,59,title,20,True)
        sheet.paste(v.view(size,label,i,480,306,118,(dx,0,32),aa=aa),(x,93))
        for col,(pt,az) in enumerate([(v.point(i,'wrist.L'),12),(v.point(i,'lowerarm01.L'),146)]):
            sheet.paste(v.view(size,label,i,238,164,34,pt,az,aa=aa),(x+242*col,405))
        for col,(pt,az) in enumerate([((dx,0,17),0),((dx,0,32),180)]):
            sheet.paste(v.view(size,label,i,238,166,55,pt,az,aa=aa),(x+242*col,574))
    return sheet

def generate(size):
    frames=(frame(size,i) for i in range(0,721,4))
    next(frames).save(v.out/f'Teagan_{size}_{track}.webp',save_all=True,append_images=frames,
                      duration=[67,67,66]*60+[500],quality=82,method=2,loop=0)
for s in (32,34):
    if single:
        frame(s,int(single[0]),2).save(v.out/f"compare_{s}_{int(single[0]):03d}.png")
        continue
    for i in ([300,360,435,480] if track=='common' else [20,40,140]):
        frame(s,i,2).save(v.out/f'compare_{s}_{i:03d}.png')
        for l in labels:
            activate(l)
            v.detail(s,l,i)
    generate(s)
    print(s,track,flush=True)
