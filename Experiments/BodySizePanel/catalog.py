"""Freeze body and pattern inputs for stage 8.2, without evaluating the fit."""
from panel import Path,root,c,json,sys
from measure import write

def prepare(b,m):
    out=c.fresh('Anny_25_Teagan_and_Simon_size_inputs')
    print(out,flush=True)
    digest=json.loads((b/'inputs.json').read_text())
    catalog=json.loads((b/'avatars.json').read_text())
    assert (m/'sources.txt').read_text().splitlines()[0]==str(b)
    rows=[]
    for name in ['teagan30','teagan32','teagan34','simon34']:
        draft=c.old/'drafts'/(name+'.json')
        path=str(draft.relative_to(root))
        pattern=json.loads(draft.read_text())
        assert digest[path]==c.sha(draft)
        assert pattern['unit']=='mm' and pattern['id']+str(pattern['size'])==name
        for key,meta in catalog.items():
            avatar=b/meta['avatar']
            assert c.sha(avatar/'A.npz')==meta['mesh'] and c.sha(avatar/'topology.npz')==meta['topology']
            rows.append(dict(id=key,garment=pattern['id'],size=pattern['size'],
                closure='closed' if name=='simon34' else 'none',avatar=str(avatar.relative_to(root)),
                pattern=path,body_sha256=meta['mesh'],topology_sha256=meta['topology'],pattern_sha256=digest[path]))
    assert len(set((r['body_sha256'],r['pattern_sha256']) for r in rows))==len(rows)==80
    write(out/'inputs.csv',rows)
    (out/'sources.txt').write_text(str(b)+'\n'+str(m)+'\n')
if __name__=='__main__':prepare(*[Path(a).resolve() for a in sys.argv[1:]])
