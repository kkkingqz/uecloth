"""V08.3. Body response and pressure-dependent seating for the editor study."""
from cases import PAIRS, MOTION, SWITCH, SETTLE, N
from pathlib import Path
import sys
from tracks import np, source, snapshot, follow_skin, save, SimpleNamespace, ProcessPoolExecutor
from axial_room import LENGTHS


def gain(code,i):
    start,end=SWITCH[code]
    span=12 if code=='W21' else 8
    stop=np.clip(min(i-start,end+span-i)/span,0,1)
    return 1-stop*stop*(3-2*stop)


def poses(ax,pair):
    code,b=pair.split('_')
    key=MOTION[code]
    m,start,n=source(ax,code,b,key)
    for h in range(0 if key=='squat' else start,start+n):
        pose=SimpleNamespace(step=h,matrix_cm=m.reader.data[h]['m'],reset=h==0 or (h==start and key!='squat'))
        x,d,_=m.reader.at(pose)
        k=m.drive(pose,x,d)
        if h>=start:
            yield m,h-start,pose,x,d,k


def scaled(m,pose,x,d,k,p):
    # p=0 removes the whole pressure response, including drag and attenuation.
    # p=1 reproduces V08.1. Always solve volume balance after changing p.
    mod=dict(k,pressure=p*k['pressure'],held=p*k['held'])
    body,_,row=snapshot(m,pose,x,d,mod)[3]
    guide=follow_skin(m,pose,body,0.)
    return body,guide,row


def surface(out,ax,pair):
    code,b=pair.split('_')
    key=MOTION[code]
    orig=ax/'tracks'/f'{pair}_{key}'
    loaded=np.load(orig/'skin.npy',mmap_mode='r')
    cloth=np.load(orig/'guide.npy',mmap_mode='r')
    static={}
    rows=[]
    dst=out/'maps'/pair
    dst.mkdir()
    def allocate(n,tag):
        return tuple(np.lib.format.open_memmap(dst/(tag+'_'+s+'.npy'),'w+','f',(n,*a.shape[1:]))
                     for s,a in [('skin',loaded),('guide',cloth)])
    arrays={tag:allocate(len(loaded),tag) for tag in ('changed','transition')}
    quiet=allocate(max(N[key],N['pull'])-SETTLE,'rest')
    def record(label,i,p,r):
        keys=['pressure','core_dyn_mm','free_dyn_mm','indent_mm','carry_mm','used','total_cc','over_room_mm']
        rows.append(dict(pair=pair,action=label,frame=i,gain=p,**{a:r[a] for a in keys}))
    for m,i,pose,x,d,k in poses(ax,pair):
        states={}
        for p,label in ((1.,'baseflow'),(0.,'changed'),(.5,'half'),(gain(code,i),'transition')):
            if p not in states:
                states[p]=scaled(m,pose,x,d,k,p)
            body,y,r=states[p]
            record(label,i,p,r)
            if label in arrays:
                arrays[label][0][i]=body
                arrays[label][1][i]=y
        np.testing.assert_allclose(states[1.][0],loaded[i],rtol=0,atol=.0002)
        np.testing.assert_allclose(states[1.][1],cloth[i],rtol=0,atol=.0002)
        if not i:
            static=states.copy()
            for j in range(len(quiet[0])):
                p=gain(code,j)
                if p not in static:
                    static[p]=scaled(m,pose,x,d,k,p)
                quiet[0][j],quiet[1][j],row=static[p]
                record('rest',j,p,row)
    save(dst/'response.csv',rows)
    print(pair,'body',len(rows),flush=True)


def stream(room,pair,nb,n,clip,mode='r'):
    path=room/(pair+'_base/sf7.bin')
    stride=12*(nb+n)
    offset=path.stat().st_size-stride*sum(LENGTHS.values())
    for name,count in LENGTHS.items():
        if name==clip:
            return np.memmap(path,'<f4',mode,offset=offset,shape=(count,nb+n,3))
        offset+=count*stride
    raise KeyError(clip)


def tracks(out,ax,pair,group,rest):
    code=pair[:3]
    if group in ('baseflow','repeat','edge'):
        src=ax/'tracks'/(pair+'_'+MOTION[code])
        return [np.load(src/(s+'.npy'),mmap_mode='r') for s in ('skin','guide')]
    tag='rest' if group=='transition' and rest else group
    return [np.load(out/'maps'/pair/(tag+'_'+s+'.npy'),mmap_mode='r') for s in ('skin','guide')]


def prepare(job):
    out,ax,pair=job
    surface(out,ax,pair)
    code,b=pair.split('_')
    key=MOTION[code]
    m,_,_=source(ax,code,b,key)
    nb,n=len(m.rest),len(m.guide)
    name=pair+'_base'
    old=ax/'room'/name
    size=(old/'sf7.bin').stat().st_size
    header=size-sum(LENGTHS.values())*12*(nb+n)
    free,y=tracks(out,ax,pair,'changed',False)
    initial=m.geo.correct(free[0].astype(float),y[0].astype(float),m.warp)
    print(pair,'free fit',m.geo.pairs(free[0].astype(float),[initial]),flush=True)
    old_shape=stream(ax/'room',pair,nb,n,'rest')[0,nb:].astype(float)*1000
    _,guide=tracks(out,ax,pair,'baseflow',False)
    for group in ('changed','transition'):
        room=out/group/'room'
        target=room/name
        target.mkdir()
        for file in ('support.bin','fabric.txt','clips.txt'):
            (target/file).symlink_to(old/file)
        with (old/'sf7.bin').open('rb') as src,(target/'sf7.bin').open('xb') as dst:
            dst.write(src.read(header))
            dst.truncate(size)
        for action in ('rest','pull',key):
            static=action!=key
            clip='main' if key=='squat' and not static else action
            skin,ynew=tracks(out,ax,pair,group,static)
            base=stream(ax/'room',pair,nb,n,clip)
            data=stream(room,pair,nb,n,clip,'r+')
            frames=max(N['pull'],N[key]) if action=='rest' else N[action]
            for h in range(frames):
                i=max(0,h-SETTLE)
                j=0 if static else i
                p=gain(code,i) if group=='transition' else 0.
                t=i if group=='transition' else j
                if p==1.:
                    data[h]=base[h]
                    continue
                # Keep the same shoulder/waist IDs and the original tug, changing
                # only the body and the offset of the anchors after reseating.
                change=(ynew[t].astype(float)-guide[j])+(1.-p)*((initial-y[0])-(old_shape-guide[0]))
                data[h,:nb]=skin[t]*.001
                data[h,nb:]=base[h,nb:]+change*.001
            data.flush()
    print(pair,'room',flush=True)


if __name__=='__main__':
    out,ax=[Path(a).resolve() for a in sys.argv[1:]]
    (out/'maps').mkdir()
    for tag in ('changed','transition'):
        room=out/tag/'room'
        room.mkdir(parents=True)
        (room/'wardrobe.txt').write_text(''.join(f'{p}_base|{p}_base\n' for p in PAIRS))
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(prepare,[(out,ax,pair) for pair in PAIRS]))
