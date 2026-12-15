"""Front projection of the cloth triangles. A measurement plot, not a beauty render."""
import sys
from pathlib import Path
import numpy as np

root,dest=map(Path,sys.argv[1:])
colors=['#abd5d7','#3c90a0','#fade83','#f49749','#bc3542']
labels=['до 5%','5–10%','10–20%','20–40%','от 40%']
lines=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 552" width="1440" height="552">',
       '<rect width="1440" height="552" fill="#f6f7f4"/>',
       '<g font-family="DejaVu Sans,sans-serif" fill="#173442">',
       '<text x="36" y="47" font-weight="bold" font-size="27">Где растягивается ткань</text>',
       '<text x="36" y="79" font-size="18">Teagan с длинным рукавом  ·  Anny A  ·  вид спереди  ·  первый повтор, кадр 120</text>']
for index,size in enumerate([30,32,34]):
    path=root/f'Teagan_{size}_repeat_1'
    cut=np.load(path/'cut.npz')
    tri=cut['tri']
    flat=cut['rest_mm'][tri]
    xyz=np.load(path/'motion_m.npy',mmap_mode='r')[-1][tri]*1000
    def lengths(p):
        return np.linalg.norm(p-np.roll(p,1,axis=1),axis=2)
    ratio=lengths(xyz)/lengths(flat)
    palette=np.searchsorted([1.05,1.10,1.20,1.40],ratio.max(axis=1))
    x=index*476+244
    lines.append(f'<text x="{x}" y="128" font-size="22" font-weight="bold" text-anchor="middle">Профиль {size}</text>')
    points=(xyz[:,:,[0,2]]*[.44,-.44]+[x,421]).round().astype(int)
    assert points.min()>=0 and points[:,:,1].min()>130 and points[:,:,1].max()<457
    order=np.argsort(-xyz[:,:,1].mean(1))
    prev=None
    for k in order:
        if prev!=palette[k]:
            if prev is not None:
                lines.append('"/>')
            prev=palette[k]
            lines.append(f'<path stroke="{colors[prev]}" stroke-width=".75" fill="{colors[prev]}" d="')
        lines.append('M%d %dL%d %d %d %dZ'%tuple(points[k].ravel()))
    lines.append('"/>')
for i,(color,label) in enumerate(zip(colors,labels)):
    x=40+i*215
    lines.append(f'<rect x="{x}" y="461" width="38" height="20" rx="3" fill="{color}"/>')
    lines.append(f'<text x="{x+50}" y="478" font-size="18">{label}</text>')
lines.append('<text x="40" y="521" font-size="17">Цвет показывает наибольшее удлинение ребра треугольника относительно плоской выкройки. Интервалы служат для отображения.</text>')
lines.append('</g></svg>')
dest.write_text(''.join(lines)+'\n')
