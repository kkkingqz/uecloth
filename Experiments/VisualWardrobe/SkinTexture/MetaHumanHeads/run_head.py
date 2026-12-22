# One run for any MetaHuman head: bake (cached) -> calibrate -> generate -> 4096 copy -> neck previews.
#   KIT=<kit>/Tools/Reference python run_head.py --face-basecolor Face_BaseColor.png --out OUTDIR \
#       [--face-normal Face_Normal.png] [--body-normal Body_Normal.png] [--neck-csv DIR] [--res 8192] \
#       [--meshes <kit>/Anny/Meshes] [--details skin_details.json] [--tone R,G,B] [--no-calibrate]
# Without --neck-csv the default tables (Mira's cut, same MetaHuman face UV) in default_neck/ are used.
import argparse, os, sys, subprocess, json, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable
TOOLS = HERE if os.path.exists(os.path.join(HERE,'bake.py')) else os.path.join(HERE, '..', 'tools')   # bake.py, glb.py, noise.py
def run(*cmd, env=None):
    print('>', ' '.join(cmd), flush=True); subprocess.run(cmd, check=True, env=env)
ap = argparse.ArgumentParser()
ap.add_argument('--face-basecolor', required=True); ap.add_argument('--face-normal'); ap.add_argument('--body-normal')
ap.add_argument('--neck-csv', default=os.path.join(HERE, 'default_neck')); ap.add_argument('--out', required=True)
ap.add_argument('--res', type=int, default=8192); ap.add_argument('--meshes'); ap.add_argument('--details', default=os.path.join(HERE,'skin_details.json'))
ap.add_argument('--tone'); ap.add_argument('--no-calibrate', action='store_true'); ap.add_argument('--bake-cache', default=os.path.join(HERE,'bake_cache'))
a = ap.parse_args()
KIT = os.environ.get('KIT'); assert KIT, 'set KIT to the folder with Meshes/Anny_S.glb and UV/Parts.* (Tools/Reference in the kit)'
os.makedirs(a.out, exist_ok=True)
bake = os.path.join(a.bake_cache, str(a.res)); bake4 = os.path.join(a.bake_cache, '4096')
for b, r in ((bake, a.res), (bake4, 4096)):
    if not os.path.exists(os.path.join(b, 'pos.npy')): run(PY, os.path.join(TOOLS,'bake.py'), KIT+'/Meshes/Anny_S.glb', str(r), b)
det = os.path.join(a.out, 'skin_details.json')
if a.no_calibrate: shutil.copy(a.details, det)
else:
    cmd = [PY, os.path.join(HERE,'calibrate_head.py'), '--face-basecolor', a.face_basecolor, '--neck-csv', a.neck_csv,
           '--bake', bake4, '--base', a.details, '--out', det]
    if a.face_normal: cmd += ['--face-normal', a.face_normal]
    if a.body_normal: cmd += ['--body-normal', a.body_normal]
    run(*cmd)
env = dict(os.environ, BODY_ONLY='1', NECK_CSV=a.neck_csv, FACE_BASECOLOR=a.face_basecolor, SKIN_DETAILS=det)
if a.tone: env['TONE_RGB'] = a.tone
pre = os.path.join(a.out, 'Anny_Body') if a.res <= 4096 else os.path.join(a.out, str(a.res), 'Anny_Body')
os.makedirs(os.path.dirname(pre), exist_ok=True)
run(PY, os.path.join(HERE,'gen.py'), pre, bake, '512', env=env)
if a.res > 4096:
    run(PY, os.path.join(HERE,'downsample.py'), pre, os.path.join(a.out,'Anny_Body'), '4096')
    shutil.copy(pre+'_report.json', os.path.join(a.out,'Anny_Body_report.json'))
if a.meshes and a.res >= 4096:
    prev = os.path.join(a.out, 'preview'); os.makedirs(prev, exist_ok=True)
    run(PY, os.path.join(HERE,'neck_preview.py'), os.path.join(a.out,'Anny_Body'), bake4, a.neck_csv,
        a.face_basecolor, a.face_normal or '-', a.meshes, prev)
print('done:', a.out)
