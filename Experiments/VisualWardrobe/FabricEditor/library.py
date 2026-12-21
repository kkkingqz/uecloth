"""V09.4. UI units throughout, convert only at the Chaos boundary."""
import hashlib
import json
import os
from pathlib import Path
import numpy as np
from catalog import item, patterns, rigs, view, SETTLE, MOTION, N, COUNT

prior,ax,h,c5=(Path(os.environ['TRP_'+key]) for key in ['CONTACT','AX','H','C5'])
groups={'W21_B_base':'SB','W21_B_top':'SB','W44_T_base':'T','W44_B_top':'closed'}

def session_groups():
    for body in 'BST':
        for code in ('W21','W44'):
            for mode in ('base','top'):
                group='T' if body=='T' else 'SB'
                if code=='W44' and mode=='top' and body!='T':
                    group='closed'
                groups[f'{code}_{body}_{mode}']=group
fabrics=json.loads(Path('Patterns/Womenswear/fabrics.json').read_text())['fabrics']
textures=json.loads((Path(__file__).parents[1]/'FabricTextures/materials.json').read_text())
names=dict(front='Перед',back='Спинка',waistband='Пояс',underband='Нижняя лента')
fields='warp weft bias bend density_g_m2 damping thickness_mm friction'.split()
low=np.array([1,1,1,.001,10,0,.1,0,0,0,0,0])
high=np.array([20000,20000,20000,1,1500,.99,10,1,1,300,300,300])
def values(key):
    return [fabrics[key]['chaos'][k] for k in fields]+[1,0,0,0]

def working(key):
    return [fabrics[key]['stretch_pct'][k] for k in ('warp','weft','bias')]

def line(data):
    return '|'.join(map(str,data))+'\n'

def panels(g):
    labels=g['panel'][g['face_uv']]
    assert (labels==labels[:,:1]).all()
    return labels[:,0]

def layers(uid):
    if uid.endswith('_skin'):
        return []
    if uid.endswith('_inner'):
        return ['W09']
    return [uid[:3]]+(['W09'] if uid.endswith('top') else [])

def original(uid):
    rows={}
    for code in layers(uid):
        g,_=item(patterns,code)
        for name in sorted(set(panels(g))):
            key='sport' if code=='W09' else 'rib'
            v=values(key)
            if code!='W09':
                v[5:8]=[.08,2.2,.35] # V09.3 control, not catalogue defaults
            rows[code+'_'+name]=(key,v)
    return rows

def dimensions(uid):
    nb=len(np.load(rigs/uid[4]/'rig.npz')['vertices_cm'])
    if uid.endswith(('_inner','_skin')):
        n=len(item(patterns,'W09')[0]['mass']) if uid.endswith('_inner') else 0
        return nb,n,N[MOTION[uid[:3]]]
    n=np.fromfile(prior/groups[uid]/'room'/uid/'support.bin','i',4)[1]
    return nb,int(n),N[MOTION[uid[:3]]]

def setup(root,uid):
    src=prior/groups[uid]
    nb,n,count=dimensions(uid)
    dst=root/'room'/uid
    dst.mkdir(parents=True)
    base=src/'room'/uid
    for name in ['fabric.txt','support.bin']:
        (dst/name).symlink_to((base/name).resolve())
    # The first playback is the exact V09.3 display. Keep its files immutable.
    (dst/'clips.txt').write_text(f'Anny {uid[4]}|{uid}|{uid}|L\nmove|{MOTION[uid[:3]]}|{count}|0|0\n')
    with (dst/'sf7.bin').open('wb') as stream:
        data=view(src/'room',uid,'move',n,nb)
        with (base/'sf7.bin').open('rb') as fp:
            stream.write(fp.read(data.offset))
        result=np.memmap(src/'main'/(uid+'.bin'),'f','r',shape=(count,n,3))
        for body,y in zip(data,result):
            body[:nb].tofile(stream)
            y.tofile(stream)
    write_panels(root,uid,n)

def write_panels(root,uid,n):
    # Keep split corners on seams and welded particle indices for display.
    order=original(uid)
    with (root/'panels.bin').open('wb') as fp:
        offset=0
        for code in layers(uid):
            g,_=item(patterns,code)
            for name in sorted(set(panels(g))):
                face=panels(g)==name
                ids=g['f'][face].ravel()+offset
                uv=g['uv'][g['face_uv'][face]].reshape(-1,2)*[.001,-.001]
                # No rotations for W09/W21/W44, see PR4 atlases.json.
                np.array([len(ids)],'<i4').tofile(fp)
                ids.astype('<i4').tofile(fp)
                uv.astype('<f4').tofile(fp)
                g["direction_coeff"][face].astype("<f4").tofile(fp)
            offset+=len(g['mass'])
        assert offset==n
    (root/'panels.txt').write_text(''.join(line([k,k[:3]+' · '+names[k[4:]],key,*v,*working(key)]) for k,(key,v) in order.items()))
    (root/'fabrics.txt').write_text(''.join(line([t['fabric'],t['name'],t['color_srgb'][1:],t['ue_tiling_per_m'],
        t['ue_cloth']['cloth'],*values(t['fabric']),*working(t['fabric'])]) for t in textures))
    (root/'uid').write_text(uid)

def parse(uid,lines):
    rows={}
    for key,text in zip(original(uid),lines.splitlines(),strict=True):
        name,preset,*raw=text.split('|')
        v=np.asarray(raw,dtype=float)
        if name!=key or preset not in fabrics or len(v) not in (12,15) or not ((low<=v[:12])&(v[:12]<=high)).all():
            raise ValueError(text)
        if not ((0<=v[12:])&(v[12:]<=300)).all():
            raise ValueError(text)
        if np.array_equal(v[12:],working(preset)):
            v=v[:12]
        rows[key]=(preset,v.tolist())
    return rows

def digest(*args):
    return hashlib.sha256(json.dumps(args,sort_keys=True,allow_nan=False).encode()).hexdigest()

def files_hash(paths):
    h=hashlib.sha256()
    for p in sorted(paths):
        with p.open('rb') as fp:
            h.update(hashlib.file_digest(fp,'sha256').digest())
    return h.hexdigest()

def fingerprint(uid):
    src=prior/groups[uid]
    files=[src/'room'/uid/k for k in ['sf7.bin','support.bin','fabric.txt','clips.txt']]
    files+=[src/'main/input'/uid/k for k in ['full.mesh','all.body']]
    files+=[patterns/c/'pattern.npz' for c in layers(uid)]
    files+=[prior/'inputs.sha256',Path('Patterns/Womenswear/fabrics.json'),Path('Binaries/Linux/libUnrealEditor-TRP.so')]
    files+=list(Path(__file__).parent.glob('*.py'))
    return files_hash(files)

def arrays(code,rows,g):
    ids=panels(g)
    val=np.zeros((len(ids),len(fields)+4))
    work=np.zeros((len(ids),4))
    for name in np.unique(ids):
        key,params=rows[code+'_'+name]
        val[ids==name]=params[:12]
        a,b,c=params[12:] or working(key)
        work[ids==name]=1+np.array([a,b,c,c])*.01
    limit=1+.01*val[:,[9,10,11,11]]
    return val,work,np.where(limit>1,limit,np.inf)

def per_vertex(g,values):
    ids=g['f'].ravel()
    weight=np.repeat(g['area_mm2'],3)
    return np.bincount(ids,weights=weight*np.repeat(values,3))/np.bincount(ids,weights=weight)

def maps(dst,uid,rows):
    # W09 is fully kinematic. Never dilute the dynamics of a free panel with its material.
    g,_=item(patterns,uid[:3])
    vals,work,limit=arrays(uid[:3],rows,g)
    avg=np.average(vals[:,:8],axis=0,weights=g['area_mm2'])
    v=np.array([per_vertex(g,x) for x in vals[:,:8].T])
    with (dst/'chaos.bin').open('wb') as fp:
        np.array([v.shape[1]],'<i4').tofile(fp)
        avg.astype('<f4').tofile(fp)
        v.astype('<f4').tofile(fp)
    np.savez(dst/'directions.npz',work=work,limit=limit)
