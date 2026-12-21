"""Pack PR4 linear masks and DirectX normals without sRGB conversion."""
from pathlib import Path
import json
import sys
from PIL import Image

root = Path(sys.argv[1])
dst = root/'packed'
dst.mkdir(exist_ok=True)
materials = json.loads((root/'tiles/materials.json').read_text())
assert len(materials) == 25
for m in materials:
    key = m['fabric']
    def load(name):
        return Image.open(root/'tiles'/key/m['maps'][name])
    rgb = load('Normal_DX').convert('RGB')
    opacity = load('Opacity').convert('L') if 'Opacity' in m['maps'] else Image.new('L',rgb.size,255)
    Image.merge('RGBA', (*rgb.split(), opacity)).save(dst/f'Weave_{key}.png')
    Image.merge('RGB',tuple(load(k).convert('L') for k in ('ColorMask','Roughness','AO'))).save(dst/f'Mask_{key}.png')
