"""Local elbow control in the neutral upper arm / forearm frame."""
from pathlib import Path
import sys
import numpy as np
from motion import ORDER, read_mesh, compose, drive, skin_matrix, column, Audit, table, elbow_weights


def evaluate(src,ue,root,b,probe,strength):
    rig=dict(np.load(src/b/'topology.npz'),**dict(np.load(src/b/'neutral.npz')))
    dense=dict(np.load(src/b/'dense.npz'))
    reserve=dict(np.load(root/b/'Reserve.npz'))
    core=dict(np.load(root/b/'bound.npz'))
    audit=Audit(root,dense,reserve,core,rig)
    pts,ref,weights,_=read_mesh(ue/'shared.bin',True)
    rest=pts[ORDER.index(b)].astype(float)*10
    binding=compose(ref[ORDER.index(b)],rig['parents'])
    track=np.load(src/b/'elbow.npz')
    motion=drive(track['transform_cm'],rig['parents'],binding)[0]
    def transform(v,w):
        return skin_matrix(dict(vertices_cm=v,indices=w['indices'],weights=w['weights'],labels=rig['labels']))
    body=transform(rest/10,weights)
    shell=transform(reserve['v']/10,reserve)
    inner=transform(core['minimum_mm']/10,dict(indices=core['minimum_indices'],weights=core['minimum_weights']))
    terms=list(elbow_weights(rest,rig))
    rows=[]
    cache={}
    for i,t in enumerate(motion):
        if probe and i not in (0,45,60,int(track['peak'])):
            continue
        token=t.tobytes()
        if token not in cache:
            p=column(t)
            skin=(body@p)*10
            r=(shell@p)*10
            c=(inner@p)*10
            tested=skin.copy()
            for ids,upper,lower,w,mix in terms:
                if np.abs(t[upper]-t[lower]).max()<=1.e-6:
                    continue
                rest4=np.c_[rest[ids],np.ones(len(ids))*10]
                dst=(rest4@t[upper].T)*(1-w[:,None])+(rest4@t[lower].T)*w[:,None]
                tested[ids]+=(dst-tested[ids])*mix[:,None]*strength
            cache[token]=dict(shift_mm=np.linalg.norm(tested-skin,axis=1).max(),**audit.test(tested,r,c))
        rows.append(dict(body=b,mode='elbow_skin',strength=strength,clip='elbow',frame=i,**cache[token]))
    audit.lib.destroy(audit.ctx)
    table(root/b/(('elbow_probe' if probe else 'elbow')+f'_{strength:g}.csv'),rows)


if __name__=='__main__':
    evaluate(*map(Path,sys.argv[1:4]),sys.argv[4],'--probe' in sys.argv,float(sys.argv[5]))
