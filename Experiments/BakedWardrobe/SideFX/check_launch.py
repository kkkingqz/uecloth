"""Sequential headless probes for the single-seat SF1 host. No account actions."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from hython_probe import available


def run(dest):
    root = Path.home()/'bin/sidefx'
    hfs = root/'hfs22.0.508'
    wrapper = root/'hython-trp'
    script = Path(__file__).resolve().with_name('hython_probe.py')
    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    tmp = Path.home()/'.cache/sidefx/tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ.update(TMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp), HOUDINI_TEMP_DIR=str(tmp))
    if available(hfs) != 1:
        raise RuntimeError('Engine Indie not available before run')
    expected = '--skip-license-modes=commercial,education,apprentice --skip-licenses=Houdini-Indie'
    if ("export HOUDINI_HYTHON_LIC_OPT='"+expected+"'") not in wrapper.read_text().splitlines():
        raise RuntimeError('Review the license filter before launching Hython')
    with (dest/'cycles.csv').open('x') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['cycle','before','during','after','exit','version','category','ui','threads','run_s','release_s'])
        for i in range(1, 6):
            before = available(hfs)
            if before != 1:
                raise RuntimeError('Engine Indie is busy')
            start = time.monotonic()
            with (dest/f'{i}.out').open('x') as stdout, (dest/f'{i}.err').open('x') as stderr:
                result = subprocess.run([wrapper, script], cwd=dest, stdin=subprocess.DEVNULL,
                                        stdout=stdout, stderr=stderr, timeout=45)
            end = time.monotonic()
            after = available(hfs)
            while after != 1 and time.monotonic()-end < 30:
                time.sleep(.5)
                after = available(hfs)
            release = time.monotonic()-end
            data = json.loads((dest/f'{i}.out').read_text()) if result.returncode == 0 else {}
            w.writerow([i, before, data.get('available'), after, result.returncode, data.get('version'),
                        data.get('category'), data.get('ui'), data.get('threads'),
                        round(end-start,3), round(release,3)])
            f.flush()
            if result.returncode or after != 1 or data['version'] != '22.0.508':
                raise RuntimeError(f'Check failed at cycle {i}')


if __name__ == '__main__':
    os.umask(0o077)
    run(Path(sys.argv[1]))
