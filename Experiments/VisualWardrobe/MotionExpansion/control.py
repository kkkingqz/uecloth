"""Reconcile the fresh 90-step smoke with the fixed 2403 baseline."""
from pathlib import Path
import sys
import numpy as np
from combined import baseline

a=Path(sys.argv[1])/'control/B/probe'
b=baseline/'B/live'
for uid in ('W09_W21_fast0','W09_W44_fast0'):
    src=(a/uid/'source.bin').read_bytes()
    with (b/uid/'source.bin').open('rb') as fp:
        assert len(src)>0 and fp.read(len(src))==src
    for key in ['guide','skin','shown']:
        x=np.load(a/uid/(key+'.npy'),mmap_mode='r')
        y=np.load(b/uid/(key+'.npy'),mmap_mode='r')[:90]
        assert x.shape==y.shape and np.isfinite(x).all()
        print(uid,key,'peak coordinate mm',abs(x-y).max()*1000.)
        if key!='shown':
            np.testing.assert_array_equal(x,y)
