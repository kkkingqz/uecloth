"""Separate failures on a stationary input from those that first appear during the clip."""
from pathlib import Path
import sys
from combined import baseline
from costs import read,save,values
import numpy as np


def onset(root):
    rows=[]
    for b in ('T','New1','New2'):
        routes={'previous':baseline,'motion':root/'motion'} if b=='T' else {
            'known':root/'known','combined':root/'combined'}
        for route,path in routes.items():
            for uid in (('W21','W09_W21') if b=='T' else ('W13',)):
                src=path/b/'live'
                bones=np.load(src/'joined.npy')
                moving=np.any(bones!=bones[0],axis=(1,2,3))
                start=int(np.flatnonzero(moving)[0])
                records=read(src/(uid+'_fast0')/'geometry.csv')
                for stage in ('guide','solver','display'):
                    select=[r for r in records if r['stage']==stage]
                    limit=values(select,'limit')
                    first=lambda v:int(np.flatnonzero(v)[0]) if v.any() else ''
                    layers=values(select,'outer_top')>0
                    folds=values(select,'outer_self')>0
                    rows.append(dict(body=b,route=route,uid=uid,stage=stage,movement=start,
                         first_over=first(limit>1),ratio0=limit[0],ratio1=limit[1],ratio35=limit[35],
                         first_fold=first(folds),first_layer=first(layers),last_layer=''
                         if not layers.any() else int(np.flatnonzero(layers)[-1]),
                         layers_non_neutral=(layers&moving).sum(),layers_neutral=(layers&~moving).sum()))
    save(root/'onset.csv',rows)


if __name__=='__main__':
    onset(Path(sys.argv[1]))
