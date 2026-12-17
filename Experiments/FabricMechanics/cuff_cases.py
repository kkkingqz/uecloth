"""01.9. Dimensions in mm until serialization. One rest pattern for all fixtures."""
from pathlib import Path
import json
import shutil
import struct
import sys

import numpy as np

from ppf_cases import save, table
from ppf_run import exported, launch
from samples import grid, check_grip

M = 60
PI = np.pi


def fixtures():
    for c in (320, 327, 328, 330, 332, 335):
        yield f'ring_{c}', c, {}
    yield 'coarse_328', 328, dict(n=20)
    for g in (3,5):
        for c in (320,327,328,330,332,335):
            yield f'gap{g}_{c}', c, dict(gap=g)
    for depth in (.5, 1.):
        yield 'compress_'+str(int(10*depth)), 335, dict(depth=depth)
    # Smaller interior margin for a valid section with < 0.1 mm of slack.
    yield 'compress_inside', 335, dict(depth=1., start=329.96)
    yield 'gap3_inside', 335, dict(gap=3, start=329.96)
    yield 'coarse_320', 320, dict(n=20)
    yield 'light_327', 327, dict(weight=.1)
    yield 'layer_05', 335, dict(stop=.5)
    yield 'layer_15', 335, dict(stop=1.5)
    yield 'pinned_327', 327, dict(pinned=True)
    yield 'bad_pin_327', 327, dict(pinned=True, start=331)
    yield 'release_327', 327, dict(start=331)
    yield 'weight_327', 327, dict(weight=True)
    # Narrowest section at -70 mm, wider toward both ends.
    for tag, z, mu in [('high',0,.30), ('smooth',0,0.), ('lower',-25,.30), ('glide',-25,0.)]:
        yield 'slide_'+tag, 332, dict(slope=.03, z=z, mu=mu)


def case(name, c, n=30, gap=4., depth=0., start=None, pinned=False, weight=False,
         slope=0., z=0., mu=.30, stop=0.):
    # c is the circular reference for the same support at a 4 mm offset.
    radius = c/(2*PI)-4-depth
    r = radius + slope*(abs(z+70)-70)
    # Any enclosing planar n-gon must contain the offset inscribed disk.
    # A regular n-gon surrounding the offset circumscribed disk suffices.
    factor = 2*n*np.tan(PI/n)
    lower = factor*(r*np.cos(PI/M)+gap)
    upper = factor*(r+gap*np.hypot(1,slope))
    assert M % n == 0
    if start is None:
        start = 329.6 if upper < 329.6 else upper+1.
    rest,tri,uv = grid(n,6,300.,60.,300.,z)
    x = grid(n,6,300.,60.,start,z)[0]
    body,faces,_ = grid(M,15,300.,300.,300.,90.)
    rad = radius+slope*(abs(body[:,2]+70)-70)
    body[:,:2] *= (rad/np.linalg.norm(body[:,:2],axis=1))[:,None]
    pins = np.arange(n if pinned else 0)
    limits = np.full(len(x),150.)
    limits[pins] = 0
    bad_pin = pinned and start > 330
    try:
        check_grip(x,tri,uv,limits,np.zeros(len(x)),np.zeros((1,2)),.10)
    except ValueError:
        assert bad_pin
    else:
        assert not bad_pin
    if lower > 330:
        section = 'impossible'
    elif upper < 330:
        section = 'witness'
    else:
        section = 'undecided'
    # An admissible lower placement exists for both taper starts.
    if slope:
        lo = radius-.03*25
        assert factor*(lo+gap*np.hypot(1,slope)) < 329.6
    fit = section
    if bad_pin:
        fit = 'grip_conflict'
    elif slope and section=='impossible':
        fit = 'witness_lower'
    elif stop and section=='impossible':
        if factor*(r-stop+gap)<330:
            fit = 'witness_compressed'
        elif factor*((r-stop)*np.cos(PI/M)+gap)<=330:
            fit = 'undecided'
    ready = not bad_pin and start < 330 and start > upper
    row = dict(case=name, n=n, gap_mm=gap, depth_mm=depth, nominal_mm=c, radius_mm=radius,
               slope=slope, top_mm=z, mu=mu, stop_mm=stop, gravity=float(weight), pins=len(pins),
               effective_mm=2*PI*(r+gap), ideal_ring_mm=factor*(r+gap),
               lower_mm=lower, witness_mm=upper, section=section, start_mm=start,
               fit=fit, grip_conflict=int(bad_pin), ppf_ready=int(ready))
    a = dict(start=x*.001, rest=rest*.001, tri=tri, uv=uv*.001,
             body=body*.001, faces=faces, pins=pins)
    return row, a


def chaos(out, row, a, mode):
    name = row['case']+'_'+mode
    path = out/'chaos'/(name+'.sample')
    n = len(a['start'])
    limits = np.full(n,150.)
    limits[a['pins']] = 0
    probe = 1 if mode=='stock' else 3
    with path.open('xb') as f:
        f.write(struct.pack('<9i6f',n,len(a['tri']),len(a['body']),len(a['faces']),
                            360,2,4,0,3,-981.*row['gravity'],.1,100,100,40,.25))
        for arr in (a['start']*100,a['tri'],a['uv']*100,limits,np.zeros(n),a['body']*100,
                    a['faces'],np.zeros((360,2))):
            np.asarray(arr, dtype='<u4' if arr.dtype.kind=='i' else '<f4').tofile(f)
        f.write(struct.pack('<iff',probe,row['gap_mm']/20,row['mu']))
        if row['stop_mm']:
            f.write(struct.pack('<ff',row['stop_mm'],30.))


def generate(out, subset=None):
    (out/'chaos').mkdir()
    rows = []
    for name, c, kw in fixtures():
        if subset is not None and name not in subset:
            continue
        row, a = case(name,c,**kw)
        rows.append(row)
        if not row['grip_conflict']:
            for mode in ('stock','reverse'):
                chaos(out,row,a,mode)
        if row['ppf_ready']:
            save(out,name,a,start=row['start_mm'],body=c,offset=row['gap_mm'],
                 gravity=9.81*row['gravity'])
            path = out/'cases'/name/'case.json'
            cfg = json.loads(path.read_text())
            cfg['cloth']['friction'] = row['mu']
            path.write_text(json.dumps(cfg,indent=2)+'\n')
    table(out/'geometry.csv',rows)


def run(out, driver):
    paths = exported(out)
    for folder in sorted((out/'cases').iterdir()):
        if folder.name not in paths:
            print('export failed',folder.name,flush=True)
            continue
        dst = folder/'session'
        shutil.copytree(paths[folder.name],dst,ignore=shutil.ignore_patterns('*.pickle','command.sh'))
        launch(folder,driver,dst,'driver',timeout=1200 if folder.name=='gap3_inside' else 90)


def retry(out,driver):
    # Keep the partial run intact. Only the wall-clock budget changes.
    for name,c,kw in fixtures():
        row,_ = case(name,c,**kw)
        if not row['ppf_ready']:
            continue
        base = out/'cases'/name
        if json.loads((base/'driver.json').read_text())['code']!='timeout':
            continue
        folder = out/'extended'/name
        if folder.exists():
            continue
        folder.mkdir(parents=True)
        launch(folder,driver,base/'session','driver',timeout=1200)


if __name__ == '__main__':
    if len(sys.argv)==4 and sys.argv[3]=='retry':
        retry(Path(sys.argv[1]),Path(sys.argv[2]))
    elif len(sys.argv)==2:
        generate(Path(sys.argv[1]))
    else:
        run(Path(sys.argv[1]),Path(sys.argv[2]))
