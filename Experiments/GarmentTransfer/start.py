from common import *
from concurrent.futures import ThreadPoolExecutor

def draft(dst,options):
    dst.mkdir()
    specialize(fit/'draft.mjs',dst/'draft.mjs','fitWaist:true,chestEase:.05',options)
    launch(dst,'draft',[node,dst/'draft.mjs',modules,dst],120)

if __name__=='__main__':
    work=fresh('Teagan_A_D_F_frozen_patterns')
    print(work,flush=True)
    paths=[driver,fit/'panels.py',fit/'fit.py',fit/'fit_cache.py',stock/'prepare.py',
           hybrid/'cache.py',here/'F.json',here/'common.py',root/'Automation/anny-women.py',
           root/'Experiments/Anny/women.json',*old.glob('drafts/teagan*.json')]
    (work/'frozen.sha256').write_text(''.join(f'{sha(p)}  {p}\n' for p in paths))
    draft(work/'straight','fitWaist:false,chestEase:.05')
    draft(work/'changed','fitWaist:false,chestEase:.08')
    assert sha(work/'straight/teagan32.json')!=sha(old/'drafts/teagan32.json')
    with ThreadPoolExecutor(3) as pool:
        tasks=[]
        for label in 'DFA':
            d=work/label
            avatar(d/'avatar',label)
            print((d/'avatar/measurements.csv').read_text(),flush=True)
            for size in (32,34):
                tasks.append(pool.submit(dress,d/str(size),d/'avatar',old/'drafts',size))
        for task in tasks:task.result()
