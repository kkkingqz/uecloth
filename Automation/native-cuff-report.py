"""Measure the native UE test on the actual triangulated contact surfaces."""
import csv
from pathlib import Path
import sys
import numpy as np


def clearance(skin, band):
    # Radial rays from the cylinder axis through each cuff vertex.
    # Intersect the outermost arm triangle at the same angle and height.
    a = skin[:-1].reshape(-1, 3)
    b = np.roll(skin[:-1], -1, axis=1).reshape(-1, 3)
    c = np.roll(skin[1:], -1, axis=1).reshape(-1, 3)
    d = skin[1:].reshape(-1, 3)
    origin = np.concatenate((a, a))
    e = np.concatenate((b, c)) - origin
    f = np.concatenate((c, d)) - origin
    query = band.reshape(-1, 3)
    ray = query.copy()
    ray[:, 2] = 0
    length = np.linalg.norm(ray, axis=1)
    ray /= length[:, None]
    delta = (query - ray * length[:, None])[:, None] - origin
    h = np.cross(ray[:, None], f)
    k = np.cross(delta, e)
    denom = (e * h).sum(-1)
    denom[np.abs(denom) < 1e-10] = np.nan
    u = (delta * h).sum(-1) / denom
    v = (ray[:, None] * k).sum(-1) / denom
    t = (f * k).sum(-1) / denom
    hit = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.000001) & (t > 0)
    # Slippage past an end is an experimental result. Count missed rays
    # explicitly and never treat them as clearance or as zero separation.
    covered = hit.any(axis=1)
    return (length - np.where(hit, t, 0).max(axis=1))[covered]


def extra_samples(band):
    """Edge midpoints and face centroids on the inner band surface."""
    a, b = band[:-1], band[1:]
    c, d = np.roll(a, -1, axis=1), np.roll(b, -1, axis=1)
    return np.concatenate([(a+b)/2, (a+c)/2, (a+d)/2, (a+b+d)/3, (a+c+d)/3, (b[-1:]+d[-1:])/2])


def measure(path):
    with path.open() as source:
        rows = list(csv.DictReader(source))
    for rest in (30, 27):
        for contact in (0, 1):
            trial = [r for r in rows if int(r['rest_cm']) == rest and int(r['contact']) == contact]
            for step in (0, 1, 5, *range(15, 121, 15)):
                sample = [r for r in trial if int(r['step']) == step]
                if [int(r['id']) for r in sample] != list(range(18 * 32)):
                    raise ValueError((path, rest, contact, step))
                points = 10 * np.array([[r[c] for c in ('x_cm', 'y_cm', 'z_cm')]
                                        for r in sample], dtype=float).reshape(18, 32, 3)
                if not np.isfinite(points).all():
                    raise ValueError("Nonfinite coordinates")
                skin, band = points[:13], points[13:]
                radii = np.linalg.norm(skin[:, :, :2], axis=2)
                if step == 0:
                    initial = radii
                change = radii - initial
                gaps = clearance(skin, band)
                extra = clearance(skin, extra_samples(band)) if step == 120 else np.empty(0)
                outer = change[[1, 2, 3, 9, 10, 11]].mean(axis=1)
                perimeter = np.linalg.norm(band[2] - np.roll(band[2], 1, axis=0), axis=1).sum()
                yield [path.stem, rest, contact, step, -change[6].mean(), change[6].std(),
                       outer.max(), gaps.min() if gaps.size else None,
                       gaps.mean() if gaps.size else None, perimeter, band[:, :, 2].mean(),
                       band.size // 3 - gaps.size, -change[6].min(),
                       extra.min() if extra.size else None, extra.size]


def profiles(root):
    """Plot the actual sampled rings. Keep scale equal on both axes."""
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="490" viewBox="0 0 1100 490">',
           '<rect width="100%" height="100%" fill="#f7f8fb"/>',
           '<g font-family="DejaVu Sans, sans-serif" fill="#202c46">',
           '<text x="40" y="45" font-size="26" font-weight="bold">Anny · центральные кольца плеча и манжеты</text>',
           '<text x="40" y="78" font-size="16">Проекция на плоскость поперёк руки через 2 с. Масштаб одинаковый, кольца могут смещаться вдоль руки.</text>']
    colors = ['#8c96aa', '#087b75', '#c05023']
    for i, label in enumerate(['Плечо без нагрузки', 'Плечо после затяжки', 'Манжета']):
        x = 40 + i * 280
        dash = 'stroke-dasharray="6 4"' if i == 0 else ''
        svg.append(f'<path d="M{x} 110 h38" stroke="{colors[i]}" {dash} stroke-width="3"/>'
                   f'<text x="{x+50}" y="116" font-size="16">{label}</text>')
    for i, solver in enumerate(('cloth', 'flesh')):
        data = np.loadtxt(root / f'anny-{solver}.csv', delimiter=',', skiprows=1, usecols=(1, 2, 3, 5, 6, 7))
        for j, size in enumerate((30, 27)):
            x = 150 + j * 265
            x += i * 530
            y = 277
            q = data[(data[:, 0] == size) & (data[:, 1] == 1)]
            before, after = [10 * q[q[:, 2] == t, 3:].reshape(18, 32, 3) for t in (0, 120)]
            svg.append(f'<text x="{x}" y="158" text-anchor="middle" font-size="18" font-weight="bold">Chaos {solver.title()} · {size} см</text>')
            for k, ring in enumerate((before[6], after[6], after[15])):
                coords = ' '.join(f'{x+1.8*b:.1f},{y-1.8*a:.1f}' for a, b, _ in ring)
                dash = 'stroke-dasharray="5 4"' if k == 0 else ''
                svg.append(f'<polygon points="{coords}" fill="none" stroke="{colors[k]}" {dash} stroke-width="2.2"/>')
            drift = after[13:, :, 2].mean()
            svg.append(f'<text x="{x}" y="420" font-size="15" text-anchor="middle">Сдвиг {drift:+.1f} мм</text>')
    svg.append('<path d="M40 457h36" stroke="#202c46" stroke-width="3"/><text x="85" y="462" font-size="14">20 мм</text></g></svg>')
    (root / 'profiles.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    root = Path(sys.argv[1])
    with (root / 'measurements.csv').open('w') as file:
        writer = csv.writer(file)
        writer.writerow('solver rest_cm contact step indent_mm indent_std_mm outside_peak_mm min_gap_mm mean_gap_mm perimeter_mm drift_z_mm missed_rays peak_indent_mm extra_min_mm extra_rays'.split())
        for solver in ('cloth', 'cloth-basic', 'flesh', 'spheres', 'anny-cloth', 'anny-cloth-basic', 'anny-flesh'):
            for row in measure(root / (solver + '.csv')):
                writer.writerow(row[:4] + [round(x, 5) if x is not None else None for x in row[4:]])
    profiles(root)
