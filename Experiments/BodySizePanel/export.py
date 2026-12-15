"""Three cold exports of the committed panel and a stage-four compatible body catalog."""
from panel import c,generate,stock,here,root,dump,sys,json,shutil,os,np,Path
from importlib.metadata import version
import platform

def export():
    d=c.fresh('Anny_25_twenty_bodies_three_exports')
    print(d,flush=True)
    profiles=json.loads((here/'profiles.json').read_text())
    assert all(profiles[k]==stock[k] for k in stock)
    assert list(profiles)==list('ABCDEFGHIJKLMNOPQRST')
    drafts=c.old/'drafts'
    inputs=[drafts/(k+'.json') for k in ['teagan30','teagan32','teagan34','simon34']]
    inputs.extend([here/'profiles.json',here/'export.py',here/'panel.py',
         *[root/'Automation'/s for s in ('anny-export.py','anny-women.py','torso_section.py')]])
    digest={str(f.relative_to(root)):c.sha(f) for f in inputs}
    dump(d/'inputs.json',digest)
    dump(d/'environment.json',dict(python=platform.python_version(),cpu=platform.machine(),
          **{k:version(k) for k in ('anny','torch','numpy','Pillow')}))
    os.environ.update(TRP_ARM_ROWS='49',OPENBLAS_NUM_THREADS='1')
    first=d/'export_1'
    hashes={}
    for rep in range(1,4):
        current=d/f'export_{rep}'
        generate(current,profiles)
        names=['topology.npz','profiles.json','measurements.csv']+[k+'.npz' for k in profiles]
        hashes[rep]={n:c.sha(current/n) for n in names}
        dump(d/'repeats.json',hashes)
        assert hashes[rep]==hashes[1]
        print(current.name,(current/'times.csv').read_text().splitlines()[-1],flush=True)
    assert len(set(hashes[1][k+'.npz'] for k in profiles))==len(profiles)
    manifest={}
    for k in profiles:
        target=d/'avatars'/k
        target.mkdir(parents=True)
        for name in ('topology.npz',k+'.npz'):shutil.copyfile(first/name,target/name)
        for alias in ('base','A'):
            if alias!=k:(target/(alias+'.npz')).symlink_to(k+'.npz')
        (target/'profile.txt').write_text(k+'\n')
        dump(target/'profiles.json',{k:json.loads((first/'profiles.json').read_text())[k]})
        assert c.sha(target/'A.npz')==c.sha(target/'base.npz')==hashes[1][k+'.npz']
        manifest[k]=dict(avatar=str(target.relative_to(d)),mesh=hashes[1][k+'.npz'],topology=hashes[1]['topology.npz'])
    dump(d/'avatars.json',manifest)
    assert all(c.sha(root/f)==h for f,h in digest.items())
if __name__=='__main__':export()
