"""Allow only complete and verified pairs of static fits into the UE run."""
from pathlib import Path
import csv, sys
from bake import Static, export, outfit
from package_io import Package, Writer, sha
from placement import control, known
from inputs import strain


def prepare(root,trial,b,*,expanded=None):
    folder=root/trial/b
    source=folder/'static'
    for case in ('none','press'):
        rows=list(csv.DictReader((source/f'W13_{b}_{case}.csv').open()))
        if [(r['step'],r['ok']) for r in rows]!=[('open','1'),('return','1')]:
            raise ValueError('incomplete static fit '+case)
    p=Package((control if expanded is None else expanded)/b/'fit/package')
    rig=p.get('body')
    guard={k[6:]:v for k,v in rig.items() if k.startswith('guard_')}
    m=Static(source,'W13',rig,guard,b,root/'primary')
    cache=folder/'fit/package'
    cache.mkdir(parents=True)
    writer=Writer(cache)
    writer.add('body',rig)
    assert writer.files['body']==p.files['body']
    export(writer,m,'W13',rig,(known if expanded is None else expanded)/'body')
    x,parts,data=outfit({'W13':m},'W13',rig)
    for skin,cloth in [(x,parts['W13']),(m.n['skin_mm'],m.guide)]:
        assert not m.geo.pairs(skin,[cloth])[0,:2].any()
        assert (strain(m.g,cloth)<=m.envelope).all()
    writer.add('set_W13',data)
    writer.finish(dict(pattern=sha(root/'primary/W13/pattern.npz'),trial=trial),b,('W13',))


if __name__=='__main__':
    prepare(Path(sys.argv[1]),*sys.argv[2:])
