"""Cross-check the serialized tracks, all contact samples and actual Blender camera bounds."""
import csv
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

from measurements import measure
from motions import CLIPS, camera_track, read_body, replay, table


def rows(src):
    with src.open() as stream:
        return list(csv.DictReader(stream))


def verify(out):
    measure(out)
    motion = rows(out/'motion.csv')
    samples = rows(out/'surfaces.csv')
    summaries = []
    for k in 'BST':
        folder = out/k
        top, body = read_body(folder)
        floor = body['vertices_cm'][:, 2].min()/100
        cameras = json.loads((folder/'views.json').read_text())
        assert {n for n, c in cameras.items() if not c['follow']} == {'front', 'back', 'left', 'right', 'front_left'}
        assert len(cameras) == 11
        for name in CLIPS:
            item, = [r for r in motion if r['body']==k and r['clip']==name]
            frames = [r for r in samples if r['body']==k and r['clip']==name]
            assert [int(r['frame']) for r in frames] == list(range(int(item['frames'])))
            assert all(int(r['new']) == int(r['lost']) == 0 for r in (frames[0], frames[-1]))
            peak = int(item['peak'])
            assert int(frames[0]['rest']) == int(next(r['pairs'] for r in rows(
                Path('Docs/Reports/BodySizePanel/surface.csv')) if r['id']==k))
            for frame in (0, -1):
                assert np.allclose(replay(folder, name, frame), body['vertices_cm'], atol=1.e-10, rtol=0)
            with np.load(folder/f'{name}.npz') as clip:
                times, transforms = clip['seconds'], clip['transform_cm']
            assert np.array_equal(times, np.load(out/'B'/f'{name}.npz')['seconds'])
            # Bound every vertex of every frame by the envelope recorded during replay.
            x = float(item['max_abs_x_cm'])+.001
            y = [float(item['min_y_cm'])-.001, float(item['max_y_cm'])+.001]
            z = [floor+float(item['min_floor_mm'])/1000-.00001,
                 floor+(float(item['max_height_cm'])+.001)/100]
            corners = np.array(list(product([-x/100, x/100], np.array(y)/100, z, [1])))
            for view in cameras.values():
                if view['follow']:
                    joint = top['labels'].tolist().index(view['follow'])
                    track = camera_track(view, top, body, transforms)
                    point = transforms[:, joint] @ np.r_[body['bone_heads_cm'][joint], 1.]
                    targets = np.column_stack([point/100, np.ones(len(point))])
                    local = np.einsum('tij,tj->ti', np.linalg.inv(track), targets)
                    assert np.allclose(local[:, :3], [0, 0, -4], atol=1e-5)
                    continue
                local = corners @ np.linalg.inv(view['world_from_camera_m']).T
                assert np.abs(local[:, :2]).max() < view['width_m']/2
                assert view['near_m'] < min(-local[:, 2]) <= max(-local[:, 2]) < view['far_m']
            changed = [r for r in frames if int(r['new'])]
            worst = max(frames, key=lambda r: int(r['new']))
            summaries.append(dict(body=k, clip=name, frames=len(frames), rest=frames[0]['rest'],
                                  frames_with_new=len(changed), first=changed[0]['frame'] if changed else '',
                                  max_new=worst['new'], worst=worst['frame'] if changed else '',
                                  at_peak=frames[peak]['new'], lost_max=max(int(r['lost']) for r in frames)))
    assert sum(r['frames'] for r in summaries) == len(samples)
    table(out/'contacts.csv', summaries)
    print(len(motion), 'clips,', len(samples), 'samples, 5 full views and 6 detail views per body')


if __name__=='__main__':
    verify(Path(sys.argv[1]))
