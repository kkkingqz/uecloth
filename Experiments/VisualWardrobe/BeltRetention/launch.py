from pathlib import Path
import json, sys
from setup_case import here, sf, prepare, matrix
import os
sys.path[:0]=[str(sf/'VellumCloth'),str(sf/'PatternShowcase')]
import run

if __name__=='__main__':
    dest,slug,b,code,mode,mm,options=sys.argv[1:]
    folder=Path(dest).resolve()/slug
    folder.mkdir()
    tags=options.split(',')
    clips=[]
    if 'long' in tags:
        clips=[('walk',0),('squat',1),('walk_again',0),('squat_again',1),('rest',0)]
    if 'move' in tags:
        clips=[('walk',0),('squat',1),('rest',0)]
    cfg=dict(slug=slug,body=b,code=code,mode=mode,mm=float(mm),band='rib' if 'rib' in tags else 'original',
             friction='slip' not in tags,rigid='rigid' in tags,
             quality='full' if 'full' in tags else 'short',clips=clips)
    (folder/'case.json').write_text(json.dumps(cfg))
    prepare(folder,b,code,mode,float(mm),clips)
    os.chdir(folder/'motion')
    run.root=matrix/b/'launcher-16'
    run.run_job(code,[here/'simulate_belt.py'],timeout=0,allow_unattributed=True)
