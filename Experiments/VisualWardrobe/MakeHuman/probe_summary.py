"""Summarize the motion probe without treating playback or contact correction as simulation."""
import csv
from pathlib import Path
import sys


def read(path):
    with path.open() as source:
        return list(csv.DictReader(source))


def summarize(out, profiles):
    rows = []
    for profile in profiles:
        probe = out/profile/'probe'
        log = (probe/'editor.log').read_text()
        assert 'hardware=1 timestamps=1 solver=CPU' in log and 'V07_COMPLETE 2' in log
        for uid in ('W09_W21', 'W09_W44'):
            case = uid+'_fast0'
            ue = read(probe/'main'/(case+'.csv'))
            data = read(probe/case/'geometry.csv')
            assert len(ue) == 90 and len(data) == 360
            assert all(int(r['dynamic']) > 0 and float(r['gpu_ms']) > 0 for r in ue)
            for stage in ('guide', 'solver', 'mix', 'display'):
                trace = [r for r in data if r['stage'] == stage and int(r['tick']) >= 36]
                assert [int(r['tick']) for r in trace] == list(range(36,90))
                def count(*keys):
                    return sum(any(int(r[k]) for k in keys) for r in trace)
                rows.append(dict(body=profile, outfit=uid, stage=stage, lift_frames=len(trace),
                                 skin_contact=count('body_outer','body_top'),
                                 self_contact=count('outer_self','top_self'), layers=count('outer_top'),
                                 added_skin=count('added'), core=count('reserve'),
                                 over=sum(float(r['limit']) > 1 for r in trace),
                                 peak_ratio=max(float(r['limit']) for r in trace),
                                 solver_to_display_mm=max(float(r['solver_display_mm']) for r in trace)
                                 if stage == 'display' else ''))
    with (out/'lift.csv').open('w') as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    summarize(Path(sys.argv[1]),sys.argv[2:] or 'BST')
