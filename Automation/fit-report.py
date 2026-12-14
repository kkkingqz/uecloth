"""Check the native resize trace, sampling clearance throughout both reversals."""
import importlib.util
import sys
from pathlib import Path
import numpy as np

spec = importlib.util.spec_from_file_location("native", Path(__file__).with_name("native-cuff-report.py"))
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)


def report(root):
    table = np.genfromtxt(root/'cycle.csv', delimiter=',', names=True)
    xyz = np.fromfile(root/'positions.bin', dtype='<f4').reshape(601, 18, 32, 3).astype(float)*10
    if not np.isfinite(xyz).all() or not np.array_equal(table['step'], np.arange(len(xyz))):
        raise ValueError('Incomplete trace')
    perimeter = np.linalg.norm(xyz[:, 15]-np.roll(xyz[:, 15],1,axis=1),axis=2).sum(1)
    np.testing.assert_allclose(perimeter, table['perimeter_cm']*10, atol=.001)
    selected = [120,132,240,360,420,480,490,505,600]
    expected = [30.]
    for target in table['target_cm'][1:]:
        expected.append(np.clip(target,expected[-1]-.25,expected[-1]+.25))
    if not np.array_equal(expected,table['rest_cm']):
        raise ValueError('Missed a target')
    if not table['indent_mm'][240] > table['indent_mm'][120] or not perimeter[240] < perimeter[120]:
        raise ValueError('No compression on tightening')
    print(root)
    print('step  free/mm   fitted/mm   depth/mm   drift/mm   min gap/mm')
    rows = []
    for t, frame in enumerate(xyz):
        if t not in selected and not (t % 15 == 0 or 120 <= t <= 142 or 240 <= t <= 262 or 360 <= t <= 379 or 420 <= t <= 455 or 480 <= t <= 530):
            continue
        band = frame[13:]
        gap = native.clearance(frame[:13], band)
        if t in selected:
            gap = np.r_[gap,native.clearance(frame[:13], native.extra_samples(band))]
            if gap.size != 832:
                raise ValueError('Incomplete surface coverage')
            print('%4d  %7.1f  %10.2f  %9.3f  %9.3f  %10.3f' % (t, table['rest_cm'][t]*10,perimeter[t],
                  table['indent_mm'][t],table['drift_mm'][t],gap.min()))
        if gap.size < 160:
            raise ValueError('Cuff outside sample')
        rows.append([t,gap.size,gap.min(),gap.max()])
    np.savetxt(root/'clearance.csv',rows,delimiter=',',header='step,rays,min_mm,max_mm',comments='',fmt=['%d','%d','%.6f','%.6f'])
    print('Minimum sampled gap, mm',min(r[2] for r in rows))
    return table


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        report(Path(arg))
