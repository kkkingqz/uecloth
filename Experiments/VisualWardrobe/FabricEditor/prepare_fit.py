import shutil
from library import Path, prior, groups, dimensions, maps, original, json
import subprocess
import sys

def prepare(dst,uid,rows):
    base=prior/groups[uid]
    src=base/'room'/uid
    folder=dst/'room'/uid
    folder.mkdir(parents=True)
    for name in ('support.bin','fabric.txt','clips.txt'):
        (folder/name).symlink_to((src/name).resolve())
    (dst/'main').mkdir()
    (dst/'main/input').symlink_to((base/'main/input').resolve())
    n=dimensions(uid)[2]
    (dst/'main/plan.txt').write_text(f'{uid} {uid} move full all fabric {n} 4 4 1 1 0 3 0 999\n')
    (dst/'rows.json').write_text(json.dumps(rows,sort_keys=True))
    maps(dst/'main',uid,rows)
    def fit(inputs):
        return {k:[p,v[6],*v[8:]] for k,(p,v) in inputs.items()}
    if fit(rows)==fit(original(uid)):
        (folder/'sf7.bin').symlink_to((src/'sf7.bin').resolve())
        if groups[uid]=='closed':
            (dst.parent/'cover').symlink_to((prior/'cover').resolve())
    else:
        shutil.copyfile(src/'sf7.bin',folder/'sf7.bin')
        with (dst/'fit.log').open('w') as fp:
            subprocess.run([sys.executable,Path(__file__).with_name('refit.py'),dst,uid,dst/'rows.json'],
                           stdout=fp,stderr=subprocess.STDOUT,check=True)

if __name__=='__main__':
    from recipes import changed
    uid=sys.argv[2]
    prepare(Path(sys.argv[1])/uid/groups[uid],uid,changed(uid))
