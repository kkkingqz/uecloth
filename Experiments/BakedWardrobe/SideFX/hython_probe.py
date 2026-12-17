"""SF1. Inspect HOM and the live product checkout, without creating a scene."""
import json
import os
from pathlib import Path
import subprocess
import sys

PRODUCT = 'Houdini-Engine-Indie'


def available(hfs):
    # Never persist sesictrl output. It includes server and license identifiers.
    result = subprocess.run(
        [str(hfs/'houdini/sbin/sesictrl'), 'print-license', '--scrub-users', '--format', 'json'],
        capture_output=True, timeout=15, check=True)
    rows = json.loads(result.stdout)['licenses']
    active = [r for r in rows if r['product'] == PRODUCT and r['has_started']
              and not r['has_expired'] and not r['disabled']]
    if len(active) != 1 or active[0]['total_tokens'] != 1:
        raise RuntimeError('SF1 requires exactly one active Engine Indie seat')
    return active[0]['available']


def probe():
    import hou
    hfs = Path(hou.getenv('HFS'))
    data = dict(version=hou.applicationVersionString(), category=str(hou.licenseCategory()),
                ui=hou.isUIAvailable(), available=available(hfs), threads=hou.maxThreads())
    print(json.dumps(data), flush=True)
    if (hou.licenseCategory() != hou.licenseCategoryType.Indie or data['ui']
            or data['available'] != 0 or os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        raise RuntimeError('Unexpected licensing or display state')
    if not Path(hou.getenv('SHFS')).samefile(hfs.parent/'shfs'):
        raise RuntimeError('Unexpected SHFS location')
    if not Path(hou.getenv('HOUDINI_TEMP_DIR')).resolve().is_relative_to(Path.home()):
        raise RuntimeError('Temporary path outside home')
    sops = hou.sopNodeTypeCategory().nodeTypes()
    if not {'vellumconstraints', 'vellumsolver', 'otissolver'} <= sops.keys():
        raise RuntimeError('Missing SOP type')
    if 'alembic' not in hou.ropNodeTypeCategory().nodeTypes():
        raise RuntimeError('Missing ROP type')


if __name__ == '__main__':
    sys.exit(probe())
