"""Render the measured geometry in a common scale and pose with the project's display suit."""
from panel import c,Path,auto,sys,json

def render_set(panel,measure):
    d=c.fresh('Anny_25_fixed_scale_front_side_and_back')
    print(d,flush=True)
    (d/'inputs.txt').write_text(f'{panel}\n{measure}\n')
    c.launch(d,'compile',['g++','-O3','-std=c++17','-shared','-fPIC',auto/'anny-studio.cpp','-o',d/'studio.so'])
    for f in ['profiles.json','topology.npz',*[k+'.npz' for k in json.loads((panel/'avatars.json').read_text())]]:
        (d/f).symlink_to(panel/'export_1'/f)
    source=(auto/'anny-sheets.py').read_text()
    assert source.count('def caption(')==1
    (d/'panel_studio.py').write_text(source[:source.index('def caption(')])
    sys.path[:0]=[str(d),str(auto)]
    sys.argv=['studio',str(d)]
    import panel_studio as studio
    for k in studio.meshes:
        model=studio.build(k,0)
        for angle,view in [(0,'front'),(90,'side'),(180,'back')]:
            im=studio.render(model,angle,640,1030,5,10 if angle==90 else 0)
            im.save(d/f'{k}_{view}.png')
        print(k,end=' ',flush=True)
    print()
    return d

if __name__=='__main__':render_set(*[Path(s).resolve() for s in sys.argv[1:]])
