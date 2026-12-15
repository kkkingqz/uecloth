from study import c,here,ThreadPoolExecutor,Path,sys
run,fits,base,geo=map(Path,sys.argv[1:])
out=c.fresh('Simon_34_panel_locations')
print(out,flush=True)
(out/'source.txt').write_text('\n'.join(sys.argv[1:]))
def measure(name):
    track,style=name.split('_')
    dst=out/name
    c.blender(dst,'measure',here/'localize.py',run/name,fits/(style+'_1'),base/track,geo/name,dst,limit=900)
    print(name,flush=True)
with ThreadPoolExecutor(4) as pool:
    list(pool.map(measure,[t+'_'+k for k in ('closed','relaxed','open') for t in ('common','paths')]))
