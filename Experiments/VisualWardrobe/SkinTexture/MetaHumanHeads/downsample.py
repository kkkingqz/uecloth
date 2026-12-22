# Downsample the maps; the normal map is averaged as vectors and renormalised.
import sys, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
src, dst, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
import os; os.makedirs(os.path.dirname(dst), exist_ok=True)
for name in ['BaseColor','Roughness']:
    Image.open(f'{src}_{name}.png').resize((n,n), Image.LANCZOS).save(f'{dst}_{name}.png', compress_level=6)
a = np.asarray(Image.open(f'{src}_Normal_DX.png')).astype(np.float32)/255*2-1
k = a.shape[0]//n
a = a.reshape(n,k,n,k,3).mean((1,3)); a /= np.linalg.norm(a,axis=-1,keepdims=True)
Image.fromarray(((a*0.5+0.5)*255+0.5).clip(0,255).astype(np.uint8),'RGB').save(f'{dst}_Normal_DX.png', compress_level=6)
