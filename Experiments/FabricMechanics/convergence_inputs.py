"""01.2. One crossed grid and isolated controls, no optimizer."""


def prepare(folder, sample):
    def add(n, sub, it=4, hz=60, shared=False, zero=False, control=None):
        label = f'grid{n:02}_s{sub:02}_i{it:02}_hz{hz:03}'
        repeats = 3 if (n == sub and n in (4, 6, 8, 12) and it == 4 and hz == 60 and not shared and not control) else 1
        clock = dict(hz=hz, drive_hz=30 if shared else hz, repeats=repeats)
        if control:
            label += '_'+control
            clock['control'] = control
        sample(folder, label+('_held' if shared else '_zero' if zero else ''), cells=n,
               force=0. if zero else .004, sub=sub, probe=1, iterations=it, clock=clock,
               multiplier=4 if control in ('stiff', 'center_stiff') else 1)

    for n in (4, 5, 6, 8, 12):
        for sub in (2, 4, 6, 8, 16):
            add(n, sub)
    for n in (5, 7, 12):
        add(n, n)
    for sub in (32, 64):
        add(4, sub)
    for it in (1, 2, 8, 16, 32):
        add(4, 4, it)
    for it in (8, 16):
        add(6, 6, it)
    for hz in (30, 120):
        add(4, 4, hz=hz)
        add(4, 240//hz, hz=hz)
    # At 30 Hz the native signal is already held for 1/30 s.
    for hz in (60, 120):
        add(4, 240//hz, hz=hz, shared=True)
    add(12, 4, zero=True)
    for sub in (4, 16, 32, 64):
        for control in ('center', 'stiff'):
            add(4, sub, control=control)

    # Confirm the small-displacement anomaly and the equal-dt result independently.
    for sub in (32, 64):
        add(4, sub, control='center_stiff')
    for hz in (30, 60, 120):
        add(6, 360//hz, hz=hz, shared=True)
