"""Adapt V08.1 and the left W22 panel to the V07 editor study. Units mm unless noted."""
from tracks import Path, sys, np, here, KEYS, CLIPS, rigs, SimpleNamespace
from inputs import matrix, Geometry, previous, patterns, item
import json, os
sys.path.insert(0,str(here.parent/'FreeCloth'))
from assets import mesh,write

SETTLE=36
LENGTHS=dict(main=217,bend=217,reach=330,rest=330,pull=187)
PROFILES=['base','sport','linen']


def garment(out,code,b):
    if code=='W22':
        g=dict(np.load(out/'sleeve.npz'))
        pin=np.load(out/'tracks'/f'{code}_{b}_flex/arm.npz')['pin']
    else:
        g,i=item(patterns,code)
        pin=g['support_distance_mm']<=25 if code=='W21' else np.isin(np.arange(len(g['mass'])),i['supports']['waistband'])
    assert np.array_equal(g['labels'][g['face_uv']],g['f'])
    return g,pin


def collider(code,b,r):
    if code=='W22':
        mask=np.array([s.endswith('.L') and s.startswith(('upperarm','lowerarm','wrist','finger','metacarpal','shoulder')) for s in r['labels']])
        limb=(mask[r['indices']]*r['weights']).sum(1)>.05
        f=r['faces']
        ids,tri=np.unique(f[limb[f].any(1)],return_inverse=True)
        return ids,tri.ravel()
    with (matrix/'Room'/b/code/'support.bin').open('rb') as fp:
        _,n,j,k=np.fromfile(fp,'i',4)
        fp.seek(n*5,1)
        ids=np.fromfile(fp,'i',j)
        faces=np.fromfile(fp,'i',k)
    return ids,faces


def pulse(i):
    return np.clip(np.minimum((i-30)/30,(120-i)/30),0.,1.)


def adapt(out,code,b,dst):
    r=np.load(rigs/b/'rig.npz')
    g,pin=garment(out,code,b)
    n=len(pin)
    ids,faces=collider(code,b,r)
    with (dst/'support.bin').open('xb') as fp:
        for a,dtype in [([0x314b5357,n,len(ids),faces.size],'i'),(pin,'B'),(~pin,'f'),(ids,'i'),(faces,'i')]:
            np.asarray(a,dtype).tofile(fp)
    geo=Geometry(previous/'geometry.so',r['faces'],g)
    keys=KEYS[code]
    with (dst/'sf7.bin').open('xb') as fp:
        np.array([0x31504653,1,60,len(LENGTHS)],'i').tofile(fp)
        for count,f in [(len(r['vertices_cm']),r['faces']),(n,g['f'])]:
            np.array([count,count,f.size],'i').tofile(fp)
            np.arange(count,dtype='i').tofile(fp)
            f.astype('i').tofile(fp)
            np.zeros((count,4),'f').tofile(fp)
        for name,steps in LENGTHS.items():
            clip=name if name in keys else keys[0]
            folder=out/'tracks'/f'{code}_{b}_{clip}'
            skin=np.load(folder/'skin.npy',mmap_mode='r')
            raw=np.load(folder/'guide.npy',mmap_mode='r')
            x=skin[0].astype(float)
            y=raw[0].astype(float)
            if code!='W22':
                y=geo.correct(x,y,g['work_ratio'])
            if name=='main':
                print(code,b,n,pin.sum(),len(ids),geo.pairs(x,[y]),flush=True)
                np.save(folder/'initial.npy',y)
            else:
                np.testing.assert_allclose(np.load(out/'tracks'/f'{code}_{b}_{keys[0]}/initial.npy'),y,atol=.001)
            pull=np.zeros_like(y)
            if code=='W21':
                pull[y[:,0]>0,2]=20.
            elif code=='W44':
                pull[:,2]=20.*np.clip((np.median(y[pin,1])-y[:,1])/70.,0,1)
            else:
                a,c,_=r['bone_heads_cm'][np.load(folder/'arm.npz')['joints']]
                pull[:]=20.*(a-c)/np.linalg.norm(a-c)
            pull[~pin]=0
            for h in range(steps):
                i=0 if name in ('rest','pull') else np.clip(h-SETTLE,0,len(raw)-1)
                (skin[i]*.001).astype('f').tofile(fp)
                z=y+(raw[i]-raw[0])
                if name=='pull':
                    z+=pulse(h-SETTLE)*pull
                (z*.001).astype('f').tofile(fp)
    return g


def generate(out):
    fabrics=json.loads((here.parents[2]/'Patterns/Womenswear/fabrics.json').read_text())['fabrics']
    room=out/'room'
    room.mkdir()
    study=out/'batch'
    catalog=[]
    plan=[]
    for b in 'SBT':
        for code,keys in KEYS.items():
            for profile in PROFILES if b=='S' else ['base']:
                uid=f'{code}_{b}_{profile}'
                dst=room/uid
                dst.mkdir()
                catalog.append(uid+'|'+uid)
                if profile=='base':
                    base=dst
                    g=adapt(out,code,b,dst)
                    inputs=study/'input'/uid
                    inputs.mkdir(parents=True)
                    n=len(g['mass'])
                    mesh(inputs/'full.mesh',SimpleNamespace(n=n),g['f'],g['uv'][g['face_uv']]*.1,np.arange(n))
                    write(inputs/'all.body',*collider(code,b,np.load(rigs/b/'rig.npz')))
                else:
                    (study/'input'/uid).symlink_to(inputs.name)
                    for file in ('sf7.bin','support.bin'):
                        os.link(base/file,dst/file)
                default=fabrics['jersey_viscose' if code=='W22' else 'rib']['chaos']
                d=default if profile=='base' else fabrics[profile]['chaos']
                (dst/'fabric.txt').write_text('|'.join(map(str,[default['density_g_m2']/1000,default['bend'],d['warp'],d['weft'],d['bias']]))+'\n')
                (dst/'clips.txt').write_text(f'Anny|{uid}|{uid}|L\n'+''.join(f'{k}|{k}|{n}|0|0\n' for k,n in LENGTHS.items()))
                for key in ['rest']+keys+(['pull','repeat'] if b=='S' else []):
                    clip='main' if key==keys[0] else 'rest' if key=='repeat' else key
                    frames=SETTLE+max(CLIPS[k][2] for k in keys) if clip=='rest' else LENGTHS[clip]
                    if key=='squat':
                        frames=SETTLE+CLIPS[key][2]
                    plan.append(f'{uid}_{key} {uid} {clip} full all base {frames} 4 4 1 1 0 1 999 999')
    (room/'wardrobe.txt').write_text('\n'.join(catalog)+'\n')
    (study/'plan.txt').write_text('\n'.join(plan)+'\n')


if __name__=='__main__':
    generate(Path(sys.argv[1]))
