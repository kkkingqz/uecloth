"""V11.2. Compile a pattern without a body, donor garment or animation."""
import json
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'PatternResource'))
from resource_pattern import build, write
from check import verify_mesh

CODE = 'W13'
RULE = dict(title='Пижамные шорты',fabric='poplin',release_mm=[[40,None]],blend_mm=40)


def make():
    root = Path.cwd()
    seams = build(CODE,root,rule=RULE,target=7950)
    write(root/'seams.csv',seams)
    folder = root/CODE
    g = dict(np.load(folder/'pattern.npz'))
    info = json.loads((folder/'pattern.json').read_text())
    boundary = verify_mesh(g)
    print('open edges',boundary,'points',len(g['mass']),'triangles',len(g['f']))
    print('supports',len(info['supports']['waistband']))
    assert {k['kind'] for k in seams} >= {'gather'}
    assert np.isfinite(g['support_distance_mm']).all()


if __name__=='__main__':
    make()
