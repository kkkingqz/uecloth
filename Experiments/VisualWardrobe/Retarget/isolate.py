"""Run only the new movement on T, also with an intentionally incomplete final quaternion."""
import csv
import shutil
import struct
import sys
from pathlib import Path


def isolate(root):
    base=root/'input'
    with (root/'tracks.csv').open() as f:
        item=next(x for x in csv.DictReader(f) if x['clip']=='travel')
    a,n=int(item['offset']),int(item['frames'])
    stream=(base/'motion.bin').read_bytes()
    magic,bones,count,rate=struct.unpack_from('<4i',stream)
    start=16+16*bones
    stride=24+16*bones
    assert (magic,bones,rate)==(602,104,60) and len(stream)==start+stride*count
    subset=stream[:8]+struct.pack('<i',n)+stream[12:start]+stream[start+a*stride:start+(a+n)*stride]
    for test in ('single','truncated'):
        dst=root/test
        (dst/'T').mkdir(parents=True)
        for key in ('bones.txt','input.bin','T/body.bin'):
            shutil.copyfile(base/key,dst/key)
        (dst/'profiles.txt').write_text('T\n')
        (dst/'motion.bin').write_bytes(subset if test=='single' else subset[:-1])
    print('travel',n,len(subset),flush=True)


if __name__=='__main__':
    isolate(Path(sys.argv[1]))
