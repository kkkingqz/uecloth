"""Generate isolated per-item copies of stock test drivers without editing earlier series."""
import json,sys,time,os,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'GarmentTransfer'))
import common as c
here=Path(__file__).resolve().parent
transfer=c.here
c.here=here
c.art=c.root/'Artifacts/SimonShirt'
def adapt(input,target,edits):
    src=input.read_text()
    for a,b in edits:
        assert src.count(a)==1,(input,a)
        src=src.replace(a,b)
    target.write_text(src)
def sources(d,style,marks):
    d.mkdir(parents=True)
    (d/'job.json').write_text(json.dumps(dict(style=style,marks=marks)))
    for f in (c.fit/'panels.py',here/'simon.py'):shutil.copy(f,d/f.name)
    # Open centre edges can meet at isolated buttons. They don't form a single manifold seam.
    adapt(c.fit/'fit.py',d/'fit.py',[
      ('from panels import cut','from simon import cut'),("teagan{size}","simon{size}"),
      ('Teagan long','Simon 34'),('mass_scale*.17','mass_scale*.13'),('nominal_kg_m2=.17','nominal_kg_m2=.13'),
      ('s.tension_stiffness=3','s.tension_stiffness=15'),('s.compression_stiffness=3','s.compression_stiffness=15'),
      ('s.shear_stiffness=1','s.shear_stiffness=5'),('s.bending_stiffness=.015','s.bending_stiffness=.05'),
      ('assert counts.max()==2 and len(np.unique(group))-len(boundary)+len(tri)==-2','assert len(np.unique(np.vstack([joined[:,[k,k-1]] for k in range(3)]),axis=0))==3*len(joined) and counts.max()==2 and not (np.diff(np.sort(joined),axis=1)==0).any()'),
      ('assert np.all(np.unique(boundary[counts==1],return_counts=True)[1]==2)','assert np.isin(np.unique(boundary[counts==1],return_counts=True)[1],[2,4]).all()')])
    adapt(c.fit/'fit_cache.py',d/'fit_cache.py',[
      ("'panels.py','fit_cache.py'","'panels.py','fit_cache.py','simon.py','job.json'"),
      ("material='knit_170_mass1000_angular', state","material='woven_130_mass1000_angular', state"),
      ("material='knit_170_mass1000_angular',state","material='woven_130_mass1000_angular',state"),
      ('assert len(seams)==10',"assert len(seams)==20+int(meta['dims_mm']['buttons']>0)")])
def draft(out):
    c.launch(out,'markers',[c.node,here/'markers.mjs',c.modules,c.old/'drafts/simon34.json',out/'markers.json'])
    return json.loads((out/'markers.json').read_text())
def trial(root,style,marks,frames=120):
    src=root/'scripts'
    sources(src,style,marks)
    c.blender(root,'fit',src/'fit.py',c.old/'avatar',c.old/'drafts',root/'panels',34,18,frames,'self_contact',0,'reference',1000,'ANGULAR')
if __name__=='__main__':
    out=c.fresh('Simon_34_closed_first_fit')
    trial(out,'closed',draft(out))
