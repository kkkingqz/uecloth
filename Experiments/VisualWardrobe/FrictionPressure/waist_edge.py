"""Release the waistband except its upper boundary. All inputs except pins are unchanged."""
from pathlib import Path
import sys
import numpy as np
from axial_room import item,patterns
from cases import cases


def upper():
    g,info=item(patterns,'W44')
    top=np.unique(g['labels'][info['contours']['waistband.top']])
    assert np.isin(top,info['supports']['waistband']).all() and len(top)==61
    return np.isin(np.arange(len(g['mass'])),top)


def create(out,ax):
    room=out/'edge/room'
    room.mkdir(parents=True)
    ids=['W21_S_base','W44_S_base','W44_B_base']
    (room/'wardrobe.txt').write_text(''.join(f'{key}|{key}\n' for key in ids))
    pin=upper()
    for key in ids:
        src=ax/'room'/key
        target=room/key
        target.mkdir()
        for name in ('clips.txt','fabric.txt','sf7.bin'):
            (target/name).symlink_to(src/name)
        if key=='W21_S_base':
            # Editor initial selection, no measured cases for this item.
            (target/'support.bin').symlink_to(src/'support.bin')
            continue
        data=bytearray((src/'support.bin').read_bytes())
        header=np.frombuffer(data,'i',4)
        assert len(pin)==header[1]
        locked=np.frombuffer(data,'u1',len(pin),16)
        assert locked.sum()==552 and locked[pin].all()
        locked[:]=pin
        np.frombuffer(data,'f',len(pin),16+len(pin))[:]=~pin
        (target/'support.bin').write_bytes(data)
    cases(out/'edge',ax)


if __name__=='__main__':
    create(*[Path(s).resolve() for s in sys.argv[1:]])
