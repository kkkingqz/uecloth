"""The same selections used in the automated Slate exercise and in isolated cold fits."""
from library import original, values

def changed(uid):
    rows=original(uid)
    if uid.startswith('W21'):
        for key in rows:
            if key.startswith('W21'):
                rows[key]=('jersey_ce',values('jersey_ce'))
        v=rows['W21_front'][1]
        v[0]=480.
        v[8]=.65
        v[9]=18.
        if uid=="W21_B_base":
            v.extend([15.,60.,45.])
    else:
        v=rows['W44_waistband'][1]
        v[4]=460.
        v[6]=3.2
        v[8]=.5
        v[10]=42.
    return rows
