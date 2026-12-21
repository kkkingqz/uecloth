from pathlib import Path
import sys

def batch(out,name):
    folder=out/name
    folder.mkdir()
    (folder/'input').symlink_to('../input')
    def add(label,clip='rapid_squats',n=55,level='trim',body='local100',option='base',sub=2,it=2,
            stride=1,refresh=1,kin=0,blend=0,change=999,undo=999):
        with (folder/'plan.txt').open('a') as f:
            print(item+'_'+label,item,clip,level,body,option,n,sub,it,stride,refresh,kin,blend,change,undo,file=f)
    for item in ['W30','W44']:
        if name in ('material','serial'):
            add('original')
            for prop in ('warp','weft','bias','bend','thickness','friction','density','damping'):
                add(prop+'_start',option=prop,change=0)
                add(prop+'_live',option=prop,change=12,undo=37)
                if name=='serial':
                    add(prop+'_keep',option=prop,change=12)
            if name=='serial':
                add('stop',n=141)
                add('damped',n=141,option='damping',change=0)
            add('rebuild',option='rebuild',change=12,undo=37)
            add('duplicate')
            continue
        if name=='refine':
            for clip,n in [('stand',61),('rapid_squats',141),('reversals',175)]:
                for level in ('trim','q50','q25'):
                    add(level+'_'+clip,clip,n,level,'all',sub=4,it=4)
                if item=='W44':
                    add('local_'+clip,clip,n,sub=4,it=2)
            continue
        if name=='cost':
            for clip,n in [('stand',61),('rapid_squats',141),('reversals',175)]:
                add('record_'+clip,clip,n,option='record')
                add('full_'+clip,clip,n,'full','all',sub=4,it=4)
                add('medium_'+clip,clip,n,'q50','local100')
                add('light_'+clip,clip,n,'q25','shell',sub=1,it=2,kin=1)
            continue
        if name=='screen':
            add('uncut',level='full',body='all',sub=4,it=4)
            add('trim',body='all',sub=4,it=4)
            add('trim22',body='all')
            add('base')
            for lev in ('q50','q25','q10'):
                add(lev,level=lev)
            for col in ('local60','local150','shell','caps'):
                add(col,body=col)
            add('kin',kin=1)
            add('hard',blend=1)
            add('simple',blend=2)
            add('sub1',sub=1)
            add('sub4',sub=4)
            add('it4',it=4)
            add('it8',it=8)
            add('hz30',stride=2)
            add('refresh',refresh=2)
            add('scalar',option='scalar')
            add('lod',option='lod',change=16,undo=39)
            add('repeat')
            continue
        raise ValueError(name)

if __name__=='__main__':
    batch(Path(sys.argv[1]),sys.argv[2])
