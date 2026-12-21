"""Same pull with the contact surface replaced by one remote triangle at the foot."""
from axial_room import Path,sys,np,rigs,KEYS,write
import os


def isolation(out):
    room=out/'isolation'
    rig=np.load(rigs/'S/rig.npz')
    bottom=rig['faces'][rig['vertices_cm'][rig['faces'],2].mean(1).argmin()]
    jobs=[]
    for code in KEYS:
        for p in ('base','linen'):
            uid=code+'_S_'+p
            dst=room/'input'/uid
            dst.mkdir(parents=True)
            os.link(out/'batch/input'/uid/'full.mesh',dst/'full.mesh')
            write(dst/'remote.body',bottom,np.arange(3))
            for k in ['rest','pull','repeat']:
                clip='pull' if k=='pull' else 'rest'
                jobs.append(f'{uid}_{k} {uid} {clip} full remote base 187 4 4 1 1 0 1 999 999')
    (room/'plan.txt').write_text('\n'.join(jobs)+'\n')


if __name__=='__main__':
    isolation(Path(sys.argv[1]))
