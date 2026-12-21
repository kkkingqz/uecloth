"""Write the uncorrected Vellum meshes to UE1 and check the editor's round trip."""
from pathlib import Path
import json
import subprocess
import sys

import numpy as np

from setup_case import matrix, repo

groups={
    'tape': {'WebbingMotion_B_665':'Original','WovenLength':'Stretch limit',
             'WovenDepth':'Body limit','WovenBoth':'Both limits'},
    'belt': {'RibMotion_B_665':'Original','LoopsBoth':'Both limits','Formed_B_665':'Formed control'}
}


def write_room(out,folder,name,title):
    src=out/name
    block=src/'motion'
    target=folder/name
    target.mkdir()
    clips=json.loads((block/'clips.json').read_text())
    rig=np.load(matrix/'B/rig.npz')
    g=np.load(src/'W49.npz')
    with np.load(block/'targets.npz') as z:
        poses,index=z['p'],z['index']
    with np.load(block/'W49/trajectory.npz') as z:
        ids,x,m=z['ids'],z['x'],len(z['mass'])
    y=x[:,m:].astype('<f4',copy=False)
    assert len(y)==len(index)==sum(c for a,c in clips.values())
    assert y.shape[1]==len(g['start'])
    with (target/'sf7.bin').open('xb') as fp:
        np.array([0x31504653,1,60,len(clips)],'<i4').tofile(fp)
        for n,f in [(len(rig['vertices_cm']),rig['faces']),(len(g['start']),g['f'])]:
            np.array([n,n,f.size],'<i4').tofile(fp)
            np.arange(n,dtype='<i4').tofile(fp)
            f.astype('<i4').tofile(fp)
            np.zeros((n,4),'<f4').tofile(fp)
        for k,i in enumerate(index):
            skin=poses[i].astype('<f4')
            skin[ids]=x[k,:len(ids)]
            skin.tofile(fp)
            y[k].tofile(fp)
    rows=[f'Anny B|{name}|{title}|L']
    rows.extend(f'{key}|{key}|{c}|{a}|0' for key,(a,c) in clips.items())
    (target/'clips.txt').write_text('\n'.join(rows)+'\n')


def check(out,folder,name):
    block=out/name/'motion'
    dest=out/'readback'/name
    dest.mkdir(parents=True)
    with (dest/'editor.log').open('xb') as log:
        subprocess.run([repo/'Experiments/BakedWardrobe/UEPlayback/editor.sh',folder,'check',
                        '-TRPGarment='+name,'-TRPSkirtExport='+str(dest)],
                       stdout=log,stderr=subprocess.STDOUT,check=True,timeout=300)
    log=(dest/'editor.log').read_text()
    with np.load(block/'W49/trajectory.npz') as z:
        y=z['x'][:,len(z['mass']):].astype('<f4',copy=False)
    for flag in ['TRP_SURFACE_CONTROLS_OK','TRP_WARDROBE_SWITCH_OK '+str(len(groups[folder.name])),
                 'TRP_SURFACE_VERIFIED '+str(len(y))]:
        assert flag in log,flag
    for clip,(a,c) in json.loads((block/'clips.json').read_text()).items():
        assert (dest/(clip+'.bin')).read_bytes()==y[a:a+c].tobytes()
    print(name,len(y),y.shape[1],'exact',flush=True)


if __name__=='__main__':
    out=Path(sys.argv[1]).resolve()
    group=sys.argv[2]
    folder=out/'room'/group
    if 'check' not in sys.argv[3:]:
        folder.mkdir(parents=True)
        for name,title in groups[group].items():
            write_room(out,folder,name,title)
        (folder/'wardrobe.txt').write_text(''.join(f'{k}|{v}\n' for k,v in groups[group].items()))
    for name in groups[group]:
        check(out,folder,name)
