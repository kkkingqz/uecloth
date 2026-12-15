"""Measure serial wardrobe preparation on three independent workers with disjoint cache roots."""
from package import *
from concurrent.futures import ThreadPoolExecutor
import shutil

def build(folder,imports,strategy):
    av=folder/'avatar'
    start=time.monotonic()
    avatar(av,'D')
    rows=[]
    catalog=folder/'catalog'
    base=[('tailored32',old/'drafts',32),('tailored34',old/'drafts',34)]
    extended=base+[('straight32',imports/'straight',32)]
    changed=base+[('straight32',imports/'changed',32)]
    def populate(phase,products):
        phases=time.monotonic()
        names=[]
        for name,drafts,size in products:
            begin=time.monotonic()
            spec=metadata(av,drafts/f'teagan{size}.json',size)
            slot=catalog/key(spec)
            hit=slot.is_dir()
            if not hit:
                temp=folder/phase/name
                dress(temp,av,drafts,size)
                staging=temp/'staging'
                compile_item(temp,av,drafts,size,staging)
                catalog.mkdir(exist_ok=True)
                staging.rename(slot)
                names.append(name)
            info=validate(slot,spec)
            assert info['key']==key(spec)
            sec=time.monotonic()-begin
            rows.append(dict(phase=phase,item=name,hit=int(hit),seconds=sec,key=key(spec),
                bytes=sum(p.stat().st_size for p in slot.iterdir()),**info['contact']))
        record(folder,phase,time.monotonic()-phases,0,0)
        return names

    selected=extended if strategy=='all' else base
    assert populate('initial',selected)==[p[0] for p in selected]
    record(folder,'until_ready',time.monotonic()-start,0,0)
    if strategy=='later':
        assert populate('add',extended)==['straight32']
    assert not populate('reuse',extended)
    if strategy=='later':
        assert populate('change',changed)==['straight32']
        assert not populate('unchanged',changed)
    # An intentionally damaged disposable copy must be rejected before use.
    first=rows[0]
    trial=folder/'corruption_test'
    shutil.copytree(catalog/first['key'],trial)
    p=trial/'runtime.bin'
    with p.open('r+b') as f:
        value=f.read(1)
        f.seek(0)
        f.write(bytes([value[0]^1]))
    ok=[]
    spec=metadata(av,old/'drafts/teagan32.json',32)
    for name in ('body','size','material','closure','algorithms','pattern','topology','profile'):
        modified={**spec,name:None}
        assert key(modified)!=first['key']
        try:validate(catalog/first['key'],modified)
        except ValueError:ok.append(name)
    try:validate(trial,spec)
    except ValueError:ok.append('corrupted')
    assert len(ok)==9
    (folder/'rejected.txt').write_text('\n'.join(ok)+'\n')
    with open(folder/'items.csv','w') as f:
        w=csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print(folder,flush=True)

def pair(j):
    for mode in (['all','later'] if j%2 else ['later','all']):
        build(out/f'{j}_{mode}',imports,mode)

if __name__=='__main__':
    imports=Path(sys.argv[1]).resolve()
    out=fresh('Anny_D_three_items_full_vs_incremental')
    print(out,flush=True)
    (out/'imports.txt').write_text(str(imports))
    for name in ('wardrobe','common','package','join','importer'):
        shutil.copy(here/f'{name}.py',out)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(pair,[1,2,3]))
