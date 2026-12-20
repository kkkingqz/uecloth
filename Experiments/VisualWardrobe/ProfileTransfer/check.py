"""Pack controls and verify an imported, independently built character."""
from pathlib import Path
import sys
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Reserve'))
from motion import CLIPS,read_body_mesh,skin_matrix,column,table,drive,compose
from package import export
from replay import check
from report import summarize,read
from remaining import locate


def native(src,ue,b):
    pts,ref,w,pick=read_body_mesh(ue,b)
    original=np.load(src/b/'dense.npz')
    binding=np.load(src/b/'bind_cm.npz')
    rest=compose(ref,binding['parents'])
    np.testing.assert_allclose(rest[0],binding['world'],atol=.0001,rtol=0)
    np.testing.assert_allclose(pts,original['vertices_cm'],atol=.0001,rtol=0)
    body=skin_matrix(dict(vertices_cm=pts,labels=binding['labels'],**w))
    result=np.memmap(ue/b/'mesh.bin.native',dtype='<f4',mode='r',shape=(len(CLIPS),70989,3))
    for i,clip in enumerate(CLIPS):
        tr=np.load(src/b/(clip+'.npz'))
        peak=int(tr['peak'])
        m=tr['transform_cm']
        _,p=drive(m,binding['parents'],rest)
        true_heads=(m[:,:,:,:3]@binding['heads'][None,:,:,None])[...,0]+m[:,:,:,3]
        error=np.linalg.norm(p-true_heads,axis=2).max()*10
        actual=result[i,pick][:,[1,0,2]]
        delta=np.linalg.norm(actual-body@column(m[peak]),axis=1).max()*10
        yield dict(body=b,clip=clip,peak=peak,joints_mm=error,native_mm=delta,
                   rest_mm=np.linalg.norm(pts-original['vertices_cm'],axis=1).max()*10)


def process(root,b):
    from prepare_maps import build
    ue=root/'Editor'
    folder=root/b
    out=folder/'summary'
    out.mkdir(exist_ok=True)
    table(out/'native.csv',list(native(root,ue,b)))
    if (folder/'shell.status').read_text().split()[1]!='ok':
        return
    start=time.perf_counter()
    # Archive the shared calibration independently of the target name.
    build(root,root,[b],np.load(root/'calibration.npz'))
    export(root,ue,root,[b])
    (folder/'pack_s.txt').write_text(str(time.perf_counter()-start)+'\n')
    for name in ['regions','independence','sections','landmarks','joints']:
        (root/'summary'/(name+'.csv')).replace(out/(name+'.csv'))
    table(out/'replay.csv',list(check(root,ue,root,b)))


def analyze(root,b):
    out=root/b/'summary'
    frames=read(root/b/'combined.csv')
    table(out/'motion.csv',[summarize(frames)])
    table(out/'clips.csv',[summarize([r for r in frames if r['clip']==key]) for key in CLIPS])
    table(out/'remaining.csv',list(locate(root,root/'Editor',root,b)))


if __name__=='__main__':
    action=sys.argv[1]
    if action=='calibration':
        template=Path(sys.argv[2])
        source=Path(sys.argv[3])
        import json
        height=json.loads((template/'S/profile.json').read_text())['height_cm']
        np.savez_compressed('calibration.npz',height_cm=height,gap_mm=np.load(source/'S/controls.npz')['gap_mm'])
    elif action=='pack':
        process(Path.cwd(),sys.argv[2])
    elif action=='analyze':
        analyze(Path.cwd(),sys.argv[2])
