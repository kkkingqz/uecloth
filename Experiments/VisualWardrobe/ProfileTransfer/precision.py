"""A/B test the editor's high-precision skin weights on the same clips and shells."""
from pathlib import Path
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check import native
from motion import run,table
from report import summarize,read


def verify(args):
    root,b=args
    test=root/'Precision16'
    folder=test/b
    folder.mkdir()
    for name in ('bound.npz','Reserve.npz'):
        shutil.copyfile(root/b/name,folder/name)
    batch=list(native(root,test/'Editor',b))
    print(b,'import verified',flush=True)
    run(root,test/'Editor',test,b,'combined')
    frames=read(folder/'combined.csv')
    return batch,[summarize(frames)], [summarize([r for r in frames if r['clip']==item['clip']]) for item in batch]


def main(root):
    test=root/'Precision16'
    shutil.copyfile(root/"check.so",test/"check.so")
    bodies=(test/'Editor/profiles.txt').read_text().splitlines()
    bodies=[b for b in bodies if (root/b/'Reserve.npz').is_file()]
    log=(test/'editor.log').read_text()
    if 'TRP_BODY_VARIANTS_COMPLETE' not in log or log.count('TRP_PROFILE_WEIGHT_BITS=16')!=len((test/'Editor/profiles.txt').read_text().splitlines()):
        raise RuntimeError('editor has not finished a high precision build')
    names=['native16','motion16','clips16']
    with ProcessPoolExecutor(max_workers=6,mp_context=mp.get_context('spawn')) as pool:
        results=list(pool.map(verify,[(root,b) for b in bodies]))
    for name,group in zip(names,zip(*results)):
        table(root/'summary'/(name+'.csv'),[row for part in group for row in part])


if __name__=='__main__':
    main(Path.cwd())
