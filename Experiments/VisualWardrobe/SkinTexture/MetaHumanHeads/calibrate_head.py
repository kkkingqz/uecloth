# Fits skin_details.json to a MetaHuman head: measures the head's face map just above the neck cut
# (blotchiness, fine grain, local redness, relief) and scales the detail settings that were tuned for Mira,
# so the body matches this head's skin. Also stores the head tone at the cut.
#   python calibrate_head.py --face-basecolor F.png [--face-normal N.png] [--body-normal B.png]
#          --neck-csv DIR --bake BAKEDIR --base skin_details.json --out head_details.json
import argparse, json, numpy as np
from PIL import Image
from scipy import ndimage
import neckcsv
Image.MAX_IMAGE_PIXELS = None
# Mira's values measured with this script (reference for the settings in the base JSON)
REF = {'mott': None, 'grain': None, 'red': None, 'slope': None, 'body_slope': None}
REF_FILE = __file__.replace('calibrate_head.py', 'calibration_ref.json')
try: REF.update(json.load(open(REF_FILE)))
except FileNotFoundError: pass

def lin(a): return np.where(a<=0.04045, a/12.92, ((a+0.055)/1.055)**2.4)
def box(a, k):
    if k <= 1: return a
    H = (a.shape[0]//k)*k; W = (a.shape[1]//k)*k
    return a[:H,:W].reshape(H//k,k,W//k,k,*a.shape[2:]).mean((1,3))

def neck_region(T, FS, mmuv, height_mm=25.0):
    """Pixel mask on the face map: from the cut up to height_mm above it, per column."""
    hs = T['w'] >= 0.5; hu = T['head'][hs,0] % 1.0; hv = T['head'][hs,1]
    cols = np.clip((hu*FS).astype(int), 0, FS-1)
    vcut = np.full(FS, np.nan); 
    for c, v in zip(cols, hv): vcut[c] = v if np.isnan(vcut[c]) else max(vcut[c], v)
    ok = ~np.isnan(vcut); xs = np.arange(FS)
    vcut = np.interp(xs, xs[ok], vcut[ok], period=FS)
    span = height_mm/mmuv
    yy = (np.arange(FS)[:,None]+0.5)/FS
    return (yy <= vcut[None,:]) & (yy >= vcut[None,:]-span)

def stats(fb, fn, mask, mmpx, target_mmpx=0.33):
    k = max(1, int(round(target_mmpx/mmpx))); m = box(mask.astype(np.float32), k) > 0.99
    fl = box(lin(fb), k); px = mmpx*k
    Y = 0.2126*fl[...,0]+0.7152*fl[...,1]+0.0722*fl[...,2]+1e-5
    s1, s2 = 2.0/px, 16.0/px
    yhp = Y/ndimage.gaussian_filter(Y,s1)-1; band = ndimage.gaussian_filter(Y,s1)/ndimage.gaussian_filter(Y,s2)-1
    red = fl[...,0]/(fl[...,1]+1e-4); rhp = red-ndimage.gaussian_filter(red,s1)
    inner = ndimage.binary_erosion(m, iterations=int(s1*2)+1)
    if inner.sum() < 1000: inner = m
    out = dict(mott=float(band[inner].std()), grain=float(yhp[inner].std()), red=float(np.percentile(rhp[inner],99)),
               mmpx=float(mmpx), measured_at_mmpx=float(px), pixels=int(inner.sum()))
    if fn is not None:
        n = box(fn, k); out['slope'] = float(np.sqrt((n[...,:2]**2).sum(-1)[inner].mean()))
    return out

def body_slope(path):
    n = np.asarray(Image.open(path).convert('RGB')).astype(np.float32)/127.5-1
    valid = n[...,2] > 0.2
    valid &= ndimage.uniform_filter(np.abs(n[...,:2]).sum(-1), 9) > 1e-3     # skip flat padding
    return float(np.sqrt((n[...,:2]**2).sum(-1)[valid].mean()))

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--face-basecolor', required=True); ap.add_argument('--face-normal')
    ap.add_argument('--body-normal'); ap.add_argument('--neck-csv', required=True); ap.add_argument('--bake', required=True)
    ap.add_argument('--base', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--write-ref', action='store_true', help='store this head as the reference (used once, for Mira)')
    a = ap.parse_args()
    pos = np.load(a.bake+'/pos.npy', mmap_mode='r')
    T = neckcsv.load(a.neck_csv, pos)
    fb = np.asarray(Image.open(a.face_basecolor).convert('RGB')).astype(np.float32)/255; FS = fb.shape[0]
    fn = np.asarray(Image.open(a.face_normal).convert('RGB')).astype(np.float32)/127.5-1 if a.face_normal else None
    if fn is not None and fn.shape[0] != FS:
        fn = np.asarray(Image.open(a.face_normal).convert('RGB').resize((FS,FS), Image.BILINEAR)).astype(np.float32)/127.5-1
    mmuv = neckcsv.mm_per_uv(T); mask = neck_region(T, FS, mmuv)
    st = stats(fb, fn, mask, mmuv/FS)
    if a.body_normal: st['body_slope'] = body_slope(a.body_normal)
    if a.write_ref:
        json.dump({k: st.get(k) for k in ('mott','grain','red','slope','body_slope')}, open(REF_FILE,'w'), indent=2)
        print('reference stored', REF_FILE)
    d = json.load(open(a.base))
    def ratio(k):
        if REF.get(k) is None or st.get(k) is None or a.write_ref: return 1.0
        return float(np.clip(st[k]/REF[k], 0.25, 4.0))
    rm, rg, rr, rs, rb = ratio('mott'), ratio('grain'), ratio('red'), ratio('slope'), ratio('body_slope')
    d['mottling']['amount'] = round(d['mottling']['amount']*rm, 4)
    d['mottling']['grain'] = round(d['mottling']['grain']*rg, 4)
    d['dark_specks']['darkness'] = round(d['dark_specks']['darkness']*rg, 4)
    d['pores']['darken'] = round(d['pores']['darken']*rg, 4)
    for sec in ('red_dots','inflammation'): d[sec]['redness'] = round(d[sec]['redness']*rr, 4)
    d['mottling']['red_strength'] = round(d['mottling']['red_strength']*rr, 4)
    d['neck']['normal_scale'] = round(d['neck']['normal_scale']*rs/rb, 4)    # neck relief follows the face, body relief follows the body map
    d['relief']['normal_scale'] = round(d['relief']['normal_scale']*rb, 4)
    d['_calibration'] = dict(head=a.face_basecolor.split('/')[-1], measured=st, reference=REF if not a.write_ref else 'this head',
                             ratios=dict(mottling=rm, grain=rg, redness=rr, neck_relief=rs, body_relief=rb))
    json.dump(d, open(a.out,'w'), indent=2, ensure_ascii=False)
    print(json.dumps(d['_calibration'], indent=1, ensure_ascii=False))
