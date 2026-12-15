from study import c,here,ThreadPoolExecutor,Path,sys
run,fits,base=map(Path,sys.argv[1:])
out=c.fresh('Simon_34_contact_and_folds')
print(out,flush=True)
(out/'source.txt').write_text('\n'.join(sys.argv[1:]))
def measure(name):
    track,style=name.split('_')
    dst=out/name
    c.blender(dst,'measure',here/'observe.py',run/name,fits/(style+'_1'),base/track,dst,
              c.root/'Experiments/GarmentCompression/geometry.py',limit=900)
    print(name,flush=True)
with ThreadPoolExecutor(4) as pool:
    list(pool.map(measure,[t+'_'+k for k in ('teagan','closed','relaxed','open') for t in ('common','paths')]))
