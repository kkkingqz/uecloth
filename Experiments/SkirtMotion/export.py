"""True-size gore outlines and UV-seamed OBJ with welded vertex indices, cm, Z up."""
from pathlib import Path
import sys,shutil,json
from pattern import *
p,d,tables,out=map(Path,sys.argv[1:])
dest=out/'review/patterns'
dest.mkdir(parents=True,exist_ok=True)
for style in styles:
    for size in sizes:
        key=style+str(size)
        spec=json.loads((p/(key+'.json')).read_text())
        assert spec==draft(style,size)
        g=np.load(p/(key+'_stretch.npz'))
        count=len(levels)*(N//8+1)
        assert len(g['uv'])==count*8
        outline=g['uv'][:count].reshape(len(levels),N//8+1,2)
        assert np.allclose(np.diff(outline[:,[0,-1],0],axis=1)[:,0]*8,g['width'])
        corners=np.vstack((outline[:,0],outline[::-1,-1]))+[14,4]
        points=' '.join(f'{x:.6f},{y:.6f}' for x,y in corners)
        title='Узкая' if style=='narrow' else 'Клёш'
        svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="28cm" height="63cm" viewBox="0 0 28 63">
<rect width="28" height="63" fill="white"/>
<g font-family="sans-serif" font-size=".52" text-anchor="middle" fill="#142635">
<text x="14" y="1.2" font-weight="bold">TRP 9 · {title} {size} · 8 одинаковых клиньев</text>
<text x="14" y="2.2">Длина 54 см · без припусков · направление основы вдоль оси</text>
<polygon points="{points}" fill="#e5f4f2" stroke="#183645" stroke-width=".045"/>
<path d="M14 4v54M{corners[10,0]} 24h{g['width'][10]/8}" fill="none" stroke-dasharray=".22 .16" stroke="#178981" stroke-width=".035"/>
<text x="14" y="3.55">{size/8:g} см</text><text x="14" y="23.5">{g['width'][10]/8:g} см</text>
<text x="14" y="58.85">{g['width'][-1]/8:g} см</text>
<path d="M9 60v.5m0 -.25h10m0 -.25v.5" fill="none" stroke="#183645" stroke-width=".04"/>
<text x="14" y="61.5">Проверка масштаба 10 см · печать 100%</text></g></svg>
'''
        (dest/(key+'.svg')).write_text(svg)
        shutil.copy(p/(key+'.json'),dest)
        if size==70:
            shutil.copy(dest/(key+'.svg'),tables)
            r=d/(key+'_A_moving_1.bin')
            n,m=np.fromfile(d/(key+'_A.bin'),'i',2)
            a=np.memmap(r,'f','r').reshape(1261,3*n+4*m+28)
            x=a[300,:3*n].reshape(n,3)
            lines=['# TRP 9, Anny A, supported 300, cm, Z up, unscaled','o '+key]
            lines.extend('v %.8f %.8f %.8f'%tuple(v) for v in x)
            uv=g['uv'].copy()
            uv[:,0]+=np.repeat(np.arange(8)*22+11,count)
            uv[:,1]=54-uv[:,1]
            uv/=176
            assert uv.min()>=0 and uv.max()<=1
            lines.extend('vt %.9f %.9f'%tuple(v) for v in uv)
            for face,indices in zip(g['tri'],g['panels']):
                lines.append('f '+' '.join(f'{v+1}/{t+1}' for v,t in zip(face,indices)))
            file=dest/(key+'_A.obj')
            file.write_text('\n'.join(lines)+'\n')
            parsed=[s.split() for s in file.read_text().splitlines()]
            v=np.array([s[1:] for s in parsed if s[0]=='v'],float)
            faces=np.array([[int(i.split('/')[0])-1 for i in s[1:]] for s in parsed if s[0]=='f'])
            assert np.array_equal(g['tri'],faces) and abs(v-x).max()<1e-6
            print(key,len(v),len(faces))
