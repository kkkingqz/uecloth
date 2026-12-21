"""Build V06.3 comparisons from unmodified guided transforms and V02.5 body data."""
import csv
from pathlib import Path
import sys

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from TissueLab.layout import LAYOUTS


def unpack(root, body):
    keys=(root/'clips.txt').read_text().splitlines()
    path=root/(body+'.bin')
    with path.open('rb') as f:
        ver,n,a,j,k=np.fromfile(f,'<i4',5)
        joints,slots=LAYOUTS[ver]
        assert (n,a,k)==(68558,26767,len(keys))
        f.seek(12*n+137100*12+n*slots*5+j*20,1)
        ids=np.fromfile(f,'<i4',a)
        f.seek(16*8+16*joints*4*8+a*(16+9)*4,1)
        offset=f.tell()
        clips={}
        for key in keys:
            frames=int(np.fromfile(f,'<i4',1)[0])
            clips[key]=np.fromfile(f,'<f4',frames*joints*12).reshape(frames,joints,3,4)
        assert not f.read()
    return path.read_bytes()[:offset],ids,clips


def guided(src,b):
    joints=len((src/'check/bones.txt').read_text().splitlines())
    m=np.memmap(src/'check'/b/'mesh.bin.motion','<f4','r',shape=(2112,4,joints,4,4))
    m=m[:,3].swapaxes(-1,-2)[:,:,[1,0,2],:][:,:,:,[1,0,2,3]]
    with (src/'tracks.csv').open() as f:
        for row in csv.DictReader(f):
            if row['clip'] in ('arms_up','turn','squat'):
                i=int(row['offset'])
                clip=m[i:i+181].copy()
                np.testing.assert_array_equal(clip,clip[::-1])
                yield row['clip'],clip


def tests(b,src,recording):
    clips=dict(guided(src,b))
    pairs=[]
    windows=set()

    def pair(kind,c,i,d,j,probe=False):
        pairs.append((kind,c,i,d,j))
        if probe:
            windows.update([(c,i),(d,j)])

    for c in list(clips):
        for i in range(16,69):
            pair(c+'_reverse',c,i,c,180-i,i in (24,42,60))
    # Identical descent to the same extreme. Repeat the very same return after a hold.
    for c in ['squat','turn']:
        sweep=clips[c][15:70:3]
        pre=np.repeat(sweep[:1],78,axis=0)
        for pause in (0,15):
            clips[c+str(pause)]=np.concatenate([pre,sweep,np.repeat(sweep[-1:],pause,axis=0),sweep[-2::-1]])
        clips[c+'stop']=np.concatenate([pre,sweep,np.repeat(sweep[-1:],90,axis=0)])
        for i in range(1,19):
            probe=i in (2,6,12,18)
            pair(c+'_speed',c,15+3*i,c+'0',78+i,probe)
            pair(c+'_pause',c+'0',96+i,c+'15',111+i,probe)
            if i<18:
                pair(c+'_fast_reverse',c+'0',78+i,c+'0',114-i,probe)
        for i in (0,1,2,3,4,5,6,8,10,12,15,18,21,24,27,30,36,42,48,60,72):
            pair(c+'_held',c+'stop',96+i,c+'stop',186,i in (0,2,6,12,24,48))
        pair(c+'_same_prefix',c+'0',96,c+'15',96,True)
    # Rigid translation of a frozen pose. Finite differences only use past samples.
    # Units of the last 16 steps are cm per 1/60 s. Final position always coincides.
    speeds=dict(up=[.5]*16, down=[-.5]*16, slower=[.25]*16,
                accelerate=[.125]*13+[.25,.375,.5], brake=[.875]*13+[.75,.625,.5],
                reverse=[-.5]*10+[-.25,0,.25,.5,.5,.5])
    for key,v in speeds.items():
        x=np.repeat(clips['squat'][42:43],97,axis=0)
        z=np.cumsum([0.]*81+v)
        x[:,:,2,3]+=(z-z[-1])[:,None]
        clips[key]=x
    for kind,c,d in [('speed','slower','up'),('direction','down','up'),
                     ('acceleration','up','accelerate'),('braking','up','brake'),
                     ('accel_brake','accelerate','brake'),('reversal','up','reverse')]:
        pair('lift_'+kind,c,96,d,96,True)

    clips['motion']=recording
    if b=='S':
        for i in range(1,19):
            pair('archive_repeat','motion',120+i,'motion',156+i,i==3)
            pair('archive_pause','motion',138+i,'motion',228+i,i==3)
        for i in range(1,31):
            pair('archive_turn','motion',261+i,'motion',336+i,i==4)
    stop=len(recording)-71
    for k in (2,3,6,12,15,24,30,48,60):
        pair('archive_stop','motion',stop+k,'motion',stop+70,k==3)
    return clips,pairs,windows


def create(src,v,dst):
    dst.mkdir()
    profiles=(v/'profiles.txt').read_text()
    assert profiles.splitlines()==list('SBT')
    (dst/'profiles.txt').write_text(profiles)
    keys=None
    for b in profiles.splitlines():
        header,ids,old=unpack(v,b)
        clips,pairs,windows=tests(b,src,old['motion'])
        if keys is None:
            keys=list(clips)
            (dst/'clips.txt').write_text('\n'.join(keys)+'\n')
        assert list(clips)==keys
        samples=set()
        for kind,c,i,d,j in pairs:
            np.testing.assert_array_equal(clips[c][i],clips[d][j],err_msg=kind)
            samples.update([(c,i),(d,j)])
        with (dst/(b+'.bin')).open('xb') as f:
            f.write(header[:16]+len(keys).to_bytes(4,'little')+header[20:])
            for x in clips.values():
                assert x.shape[1:]==old['motion'].shape[1:] and x.dtype=='<f4' and np.isfinite(x).all()
                f.write(len(x).to_bytes(4,'little'))
                x.tofile(f)
        with (dst/(b+'.txt')).open('x') as f:
            for c,i in sorted(samples,key=lambda p:(keys.index(p[0]),p[1])):
                print(c,i,int((c,i) in windows),file=f)
        with (dst/(b+'.csv')).open('x') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow(['test','a','i','b','j'])
            writer.writerows(pairs)
        print(b,len(pairs),len(samples),len(windows),sum(map(len,clips.values())),flush=True)


if __name__=='__main__':
    create(*map(Path,sys.argv[1:]))
