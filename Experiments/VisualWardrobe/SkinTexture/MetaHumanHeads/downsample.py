# Downsample the maps; the normal map is averaged as vectors and renormalised.
import sys, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
src, dst, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
import os; os.makedirs(os.path.dirname(dst), exist_ok=True)
def channels(arr, n):
    return np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(arr[..., c]), 'F').resize((n,n), Image.LANCZOS))
                     for c in range(arr.shape[-1])], -1)
# BaseColor is averaged in linear light, then converted back to sRGB.
c = np.asarray(Image.open(f'{src}_BaseColor.png').convert('RGB')).astype(np.float32)/255
c = np.where(c<=0.04045, c/12.92, ((c+0.055)/1.055)**2.4)
c = channels(c, n).clip(0,1)
c = np.where(c<=0.0031308, c*12.92, 1.055*c**(1/2.4)-0.055)
Image.fromarray((c*255+0.5).clip(0,255).astype(np.uint8),'RGB').save(f'{dst}_BaseColor.png', compress_level=6)
del c
Image.open(f'{src}_Roughness.png').resize((n,n), Image.LANCZOS).save(f'{dst}_Roughness.png', compress_level=6)
a = np.asarray(Image.open(f'{src}_Normal_DX.png')).astype(np.float32)/255*2-1
k = a.shape[0]//n
a = a.reshape(n,k,n,k,3).mean((1,3)); a /= np.linalg.norm(a,axis=-1,keepdims=True)
Image.fromarray(((a*0.5+0.5)*255+0.5).clip(0,255).astype(np.uint8),'RGB').save(f'{dst}_Normal_DX.png', compress_level=6)
