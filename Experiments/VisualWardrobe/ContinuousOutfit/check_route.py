"""Check all route frames, including the first frame of each action."""
import sys
from pathlib import Path
from DressedMotion.audit import read,verify

if __name__=='__main__':
    cache,out=map(Path,sys.argv[1:3])
    starts={int(r['first']) for r in read(out/'segments.csv')}
    verify(cache,out,sys.argv[3:],dict(joined={0},cold=starts))
