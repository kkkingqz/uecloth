"""Compact publication tables. Physical and rendered surfaces use the same directional metric."""
import csv
import sys
import hashlib
from PIL import Image
from library import Path, groups, dimensions, np, patterns, item, view, SETTLE, textures, panels
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from FabricEditor.audit import save, points, strain

def stretch(root,uid):
    nb,n,count=dimensions(uid)
    dst=root/'3'/groups[uid]
    with np.load(dst/'main/directions.npz') as d:
        limit=d['limit']
    j=0 if uid.startswith('W21') else 1
    g,_=item(patterns,uid[:3])
    selected=np.flatnonzero(np.isfinite(limit[:,j]))
    assert len(selected)
    pin=np.fromfile(dst/'room'/uid/'support.bin','u1',n,offset=16).astype(bool)
    rows=[]
    for key,y in [('guide',view(dst/'room',uid,'move',n,nb)[:count,nb:]),
                  ('solver',points(dst/'main'/(uid+'.solver'),n,count)),
                  ('display',points(dst/'main'/(uid+'.bin'),n,count))]:
        ratios=np.array([strain(g,a[:len(g['mass'])].astype(float)*1000)[selected,j] for a in y[SETTLE:]])
        over=ratios>limit[selected,j]
        frame,tri=np.unravel_index(ratios.argmax(),ratios.shape)
        f=selected[tri]
        rows.append(dict(case=uid,stage=key,panel=panels(g)[f],direction=('warp','weft')[j],
                         max_pct=round((limit[f,j]-1)*100,3),actual_peak_pct=round((ratios.max()-1)*100,3),
                         peak_frame=frame,face=f,pinned_corners=int(pin[g['f'][f]].sum()),
                         frames_exceeding=int(over.any(1).sum()),frames=len(ratios),
                         median_faces_exceeding=float(np.median(over.sum(1))),faces=len(selected)))
    return rows

def preview(path):
    log=(path/'run.log').read_text()
    assert 'V94_COMPLETE W49 0' in log and 'Error:' not in log and 'Failed to compile Material' not in log
    rows=[]
    def image(key):
        # Exclude Slate. All poses for the 25 detail shots have identical geometry.
        return np.array(Image.open(path/(key+'.png')).convert('RGB'))[:,320:]
    for key in [b+'_'+c for b in 'BST' for c in ['W09','W21','W30','W44','W49']]:
        a=image(key)
        assert np.any(a)
    assert not np.array_equal(image('T_W49'),image('tinted'))
    for t in textures:
        a=image('detail_'+t['fabric'])
        rows.append(dict(fabric=t['fabric'],repeat_mm=t['repeat_mm'][0],srgb=t['color_srgb'],
                         viewport_sha256=hashlib.sha256(a.tobytes()).hexdigest()))
    assert len(set(x['viewport_sha256'] for x in rows))==25
    return rows

if __name__=='__main__':
    dest,studio,*sources=map(Path,sys.argv[1:])
    assert {s.name for s in sources}==set(groups)
    save(dest/'tiles.csv',preview(studio))
    save(dest/'stretch.csv',[r for s in sources for r in stretch(s,s.name)])
    for kind in ['contacts','requests','repeat']:
        rows=[]
        for path in sources:
            with (path/(kind+'.csv')).open() as stream:
                rows.extend(csv.DictReader(stream))
        save(dest/(kind+'.csv'),rows)
