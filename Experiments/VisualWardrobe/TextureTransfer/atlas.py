"""Static authoring aids from UV corner data. No rendering or reprojection."""
import csv
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

SIZE = 4096
COLORS = ['#ebc897','#69bdd8','#fc884e','#7acc7a','#b28add','#ffcd36','#5085d5',
          '#e45b79','#70e6ca','#995b36','#c8d86d','#f89ccf','#328880','#a15bc9']


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+'\n')


def guides(folder, f, uv, corners, groups, names):
    folder.mkdir(parents=True, exist_ok=True)
    # Match the same physical edge across seams, oriented by common vertex ID.
    v = np.column_stack([f.ravel(),np.roll(f,-1,1).ravel()])
    t = np.column_stack([corners.ravel(),np.roll(corners,-1,1).ravel()])
    swap = v[:,0] > v[:,1]
    v[swap] = v[swap,::-1]
    t[swap] = t[swap,::-1]
    labels = np.repeat(groups,3)
    order = np.lexsort((v[:,1],v[:,0]))
    same = (v[order[:-1]] == v[order[1:]]).all(1)
    assert not (same[1:] & same[:-1]).any()
    a,b = order[:-1][same],order[1:][same]
    boundary = np.ones(len(t),bool)
    continuous = (t[a] == t[b]).all(1)
    boundary[a[continuous]] = boundary[b[continuous]] = False
    with (folder/'seams.csv').open('w') as out:
        table = csv.writer(out,lineterminator='\n')
        table.writerow('part_a u0 v0 u1 v1 part_b u0b v0b u1b v1b'.split())
        for i,j in zip(a[~continuous],b[~continuous],strict=True):
            table.writerow([names[labels[i]],*uv[t[i]].ravel(),names[labels[j]],*uv[t[j]].ravel()])
    xy = uv.astype(float)*[SIZE,-SIZE]+[0,SIZE]
    assert xy.min()>=0 and xy.max()<=SIZE
    assert np.all(groups>=0)
    wire = Image.new('LA',(SIZE,SIZE),(255,0))
    edge = Image.new('LA',(SIZE,SIZE),(255,0))
    draw, outline = ImageDraw.Draw(wire), ImageDraw.Draw(edge)
    for i,j in np.unique(t,axis=0):
        draw.line(tuple(xy[[i,j]].ravel()),fill=(255,255))
    for i,j in t[boundary]:
        outline.line(tuple(xy[[i,j]].ravel()),fill=(255,255),width=2)
    wire.save(folder/'Wire.png')
    edge.save(folder/'Outline.png')
    # Fill each chart at pixel centres by even-odd scan lines including holes.
    ids = np.zeros((SIZE,SIZE),np.uint8)
    legend = []
    for k,name in enumerate(names):
        spans = [[] for _ in range(SIZE)]
        for i,j in t[boundary & (labels==k)]:
            (x,y),(u,w) = sorted(xy[[i,j]],key=lambda p:p[1])
            for row in range(int(np.ceil(y-.5)), int(np.ceil(w-.5))):
                col = x+(u-x)*(row+.5-y)/(w-y)
                spans[row].append(int(np.ceil(col-.5)))
        for row,line in enumerate(spans):
            line.sort()
            for l,r in zip(line[::2],line[1::2],strict=True):
                assert not ids[row,l:r].any(), (name,row,l,r)
                ids[row,l:r] = k+1
        y,x = np.where(ids == k+1)
        legend.append(dict(part=name,color=COLORS[k],pixels=len(x),
                           bounds_px=[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]))
    palette = np.array([[0,0,0]]+[list(bytes.fromhex(c[1:])) for c in COLORS],np.uint8)
    Image.fromarray(palette[ids]).save(folder/'Parts.png')
    Image.fromarray(np.where(ids,255,0).astype(np.uint8)).save(folder/'Mask.png')
    write(folder/'Parts.json',legend)
    print(folder.name, len(names), len(a)-continuous.sum(), (ids>0).sum(),flush=True)
