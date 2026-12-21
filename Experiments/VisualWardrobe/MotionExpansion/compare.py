"""V11.5. Aggregate flags only within one route and one experiment."""
from pathlib import Path
import sys
from combined import baseline, profiles, shorts
from collect import cache_for, read, save, sha, Package

COUNTS='n body_frames self_frames layer_frames over held_over reversed inherited added core clean all_clear'.split()


def report(root):
    groups=[('control',baseline,15),('V11.1',profiles,10),('V11.2',shorts,3),
            ('V11.3',root/'motion',15),('V11.4_known',root/'known',2),
            ('V11.4_joint',root/'combined',2)]
    per_pair=[]
    totals=[]
    for trial,path,count in groups:
        rows=read(path/'quality.csv')
        assert len(rows)==count*4
        for stage in ('guide','solver','mix','display'):
            data=[a for a in rows if a['stage']==stage]
            assert len(data)==count
            total={k:sum(int(r[k]) for r in data) for k in COUNTS}
            worst=max(data,key=lambda r:float(r['peak']))
            totals.append(dict(trial=trial,stage=stage,sets=count,**total,
                    clear_pct=100*total['all_clear']/total['n'],peak=worst['peak'],
                    worst_body=worst['body'],worst_uid=worst['uid']))
            if stage=='display':
                for r in data:
                    per_pair.append(dict(trial=trial,body=r['body'],uid=r['uid'],
                           **{k:r[k] for k in COUNTS},peak=r['peak'],pin_mm=r['pin_mm']))
    save(root/'totals.csv',totals)
    save(root/'pairs.csv',per_pair)
    # A fixed skeleton input is shared by all sets. A change of route must
    # also leave the W13 package and its common source components untouched.
    materials=[]
    for b in ('B','S','T','New1','New2'):
        path=cache_for(root,b)
        p=Package(path)
        for name,expected in p.files.items():
            assert sha(path/(name+'.npz'))==expected
        routes=['motion'] if b in ('B','S','T') else ['known','combined']
        if len(routes)>1:
            assert p.files['item_W13']==Package(shorts/'oriented/B/fit/package').files['item_W13']
            assert p.files['body']==Package(profiles/b/'fit/package').files['body']
        for phase in routes:
            records=[r for r in read(root/phase/'capture.csv') if r['body']==b]
            assert len(records)==len(p.sets)
            same=len({r['source_sha'] for r in records})
            assert same==1
            resources={r['file']:r for r in read(root/phase/'resource.csv') if r['body']==b}
            assert resources['index.json']['sha256']==sha(path/'index.json')
            item=path/'item_W13.npz'
            materials.append(dict(body=b,route=phase,outfits=len(records),sources=same,
                  compile_ms=records[0]['compile_ms'],bytes=resources['joined.npy']['bytes'],
                  package_sha=sha(path/'index.json'),body_sha=p.files['body'],
                  new_fit_bytes=sum(f.stat().st_size for f in [path/'fit_W13.npz',path/'set_W13.npz']) if item.exists() else 0,
                  W13_sha=p.files.get('item_W13','')))
    save(root/'reuse.csv',materials)


if __name__=='__main__':
    report(Path(sys.argv[1]))
