"""Paired 60 Hz rest, motion and prescribed tug on the V08.2 room."""
from pathlib import Path
import sys

PAIRS=['W21_S','W44_S','W21_B','W44_B']
MOTION={'W21':'bend','W44':'squat'}
N={'bend':217,'squat':132,'pull':187}
SETTLE=36
SWITCH={'W21':(45,85),'W44':(34,70)}


def options(pair,profile):
    start,end=SWITCH[pair[:3]]
    if profile in ('drop','rise'):
        return ('skin0' if profile=='drop' else 'skin95',start+SETTLE,end+SETTLE)
    return dict(dry='skin95',normal='base',zero='skin0')[profile],0,999


def cases(folder,ax):
    (folder/'input').symlink_to(ax/'batch/input',target_is_directory=True)
    lines=[]
    group=folder.name
    for pair in PAIRS:
        garment=pair[:3]
        move=MOTION[garment]
        if group=="edge":
            if garment!="W44":
                continue
            profiles=["zero","normal","drop"]
        elif group=="repeat":
            if not pair.endswith("S"):
                continue
            profiles=["zero","normal","drop"]
        elif group=='baseflow':
            profiles=['zero','normal','dry','drop']+(['rise'] if pair.endswith('S') else [])
        elif group=='changed':
            profiles=['zero','normal']+(['dry'] if pair.endswith('S') else [])
        else:
            assert group=='transition'
            profiles=['normal','drop']
        for p in profiles:
            option,on,off=options(pair,p)
            for action in ['rest','pull',move]:
                clip='main' if action=='squat' else action
                frames=max(N[move],N['pull']) if action=='rest' else N[action]
                lines.append(f'{pair}_{p}_{action} {pair}_base {clip} full all {option} {frames} 4 4 1 1 0 1 {on} {off}')
    (folder/'plan.txt').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    folder,ax=map(lambda s:Path(s).resolve(),sys.argv[1:])
    cases(folder,ax)
