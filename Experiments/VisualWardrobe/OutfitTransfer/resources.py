"""Verify immutable pattern resources, profile keys and static costs on the three bodies."""
import json,re,sys
from pathlib import Path
import numpy as np
from package_io import CODES,SETS,Package,sha,key
from restore import reconstruct
from costs import read,save


def inspect(root,archive,bodies='BST'):
    defaults=Package(archive)
    seen=set()
    rows=[]
    sizes=[]
    for body in bodies:
        folder=root/body
        # The first B control preceded the additional S/T repair loop.
        recipe=root/'regen'/body if (root/'regen'/body).exists() else folder
        p=Package(folder/'fit/package')
        check=Package(recipe/'fit/package')
        assert p.body==check.body==body
        assert p.files==check.files and p.index['keys']==check.index['keys']
        if body=='B':
            assert p.files==defaults.files and p.index['keys']==defaults.index['keys']
        assert not {'core_cm','transform_cm','lookup'}.intersection(p.get('body'))
        assert not any(v.ndim and v.shape[0]==1027 for v in p.get('body').values())
        for name in check.files:
            check.get(name)
        source=json.loads((recipe/'fit/sources.json').read_text())
        assert all(sha(Path(path))==h for path,h in source.items())
        assert all(Path(path).suffix not in ('.npy','.solver') for path in source)
        fitlog=(recipe/'build.log').read_text()
        fit,total=map(float,re.search(r'BUILT 5 placement_s ([.\d]+) total_s ([.\d]+)',fitlog).groups())
        reopen=float((recipe/'reuse.log').read_text().split()[-1])
        files=list(p.path.iterdir())
        size=sum(t.stat().st_size for t in files)
        share=sum(t.stat().st_size for t in files if t.name.startswith('item_'))
        sizes.append(dict(body=body,total_bytes=size,items_bytes=share,body_bytes=(p.path/'body.npz').stat().st_size,
            new_bytes=size-share,fit_s=fit,package_s=total,reopen_s=reopen,
            body_sha=p.files['body'],skeleton_sha=sha(folder/'live/main/motion'/(body+'.bin'))))
        base=p.get('body')['stand_mm']
        base_before=base.copy()
        stage=recipe/'fit'/(recipe/'fit/placement.txt').read_text().strip()
        for uid in SETS:
            b,layers,state=p.open(uid)
            keys=p.index['keys']
            assert keys[uid] not in seen
            seen.add(keys[uid])
            for other in set(bodies)-{body}:
                assert key(p.files,uid,other)!=keys[uid]
            skin,parts=reconstruct(p,uid)
            # Remove the static load using only the saved support indices.
            bare=skin.copy()
            bare[state['ids']]=base[state['ids']]
            np.testing.assert_array_equal(bare,base_before)
            np.testing.assert_array_equal(b['stand_mm'],base_before)
            for code,(g,v) in zip(uid.split('_'),layers,strict=True):
                assert p.files['item_'+code]==defaults.files['item_'+code]
                assert len(v['pin'])==len(g['mass'])
                if code!='W09':
                    faces=v['collider_faces']
                    ids=v['collider']
                    assert ids.min()>=0 and ids.max()<len(base)
                    assert faces.min()>=0 and faces.max()<len(ids)
                placement=read(stage/f'{code}_{body}_press.csv')[0]
                rows.append(dict(body=body,uid=uid,code=code,pattern_sha=p.files['item_'+code],
                     key=keys[uid],points=len(v['pin']),pinned=int(v['pin'].sum()),
                     colliders=len(v['collider']) if code!='W09' else 0,
                     max_skin_change_mm=np.linalg.norm(skin-base,axis=1).max(),
                     single_press_mm=float(placement['indent_mm']),
                     set_bytes=(p.path/f'set_{uid}.npz').stat().st_size,
                     fit_bytes=(p.path/f'fit_{code}.npz').stat().st_size,
                     item_bytes=(p.path/f'item_{code}.npz').stat().st_size))
    assert len(seen)==len(SETS)*len(bodies)
    save(root/'resources.csv',rows)
    save(root/'preparation.csv',sizes)


if __name__=='__main__':
    inspect(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:] or 'BST')
