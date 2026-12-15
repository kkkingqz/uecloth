"""Prepare open Anny body-size controls using the standard TRP exporter."""
import sys,os,csv,json,shutil,hashlib,time
from pathlib import Path
import numpy as np
from datetime import datetime,timezone
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.insert(0,str(here.parent/'GarmentTransfer'))
import common as c
c.art=root/'Artifacts/BodySizePanel'
c.here=here
auto=root/'Automation'
stock=json.loads((here.parent/'Anny/women.json').read_text())['profiles']
stock['F']=json.loads((here.parent/'GarmentTransfer/F.json').read_text())
axes=['height','bust','shoulder_span','arm','waist','hips','arm_length','leg_length']
knobs=[[],['bust-circ'],['shoulder-dist'],['upperarm-circ'],['waist-circ'],['hips-circ'],
       ['upperarm-length','lowerarm-length'],['upperleg-height','lowerleg-height']]
def modify(x,label):
    s=stock['A'].copy()
    s.update(description=label,height_cm=s['height_cm']+float(x[0]))
    m=s['local_changes'].copy()
    for keys,value in zip(knobs[1:],x[1:]):
        for k in keys:
            key='measure-'+k+'-incr'
            m[key]=float(m.get(key,0)+value)
    s['local_changes']=m
    return s
def dump(file,data):
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def generate(d,profiles):
    d.mkdir(exist_ok=True,parents=True)
    dump(d/'women.json',dict(primary='A',profiles=profiles))
    src=(auto/'anny-women.py').read_text()
    assert src.count("exporter.SOURCE/'women.json'")==1
    (d/'generate.py').write_text(src.replace("exporter.SOURCE/'women.json'","out/'women.json'"))
    (d/'anny-export.py').symlink_to(auto/'anny-export.py')
    c.launch(d,'generation',[sys.executable,'-c',
        'import sys,runpy;sys.path.insert(0,"Automation");sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0])',
        d/'generate.py',d],900)
def limbs(d,k):
    labels=list(np.load(d/'topology.npz')['labels'])
    g=np.load(d/f'{k}.npz')
    v=g['bone_heads_cm']
    out={}
    for tag,bones in [('arm',['upperarm01','lowerarm01','wrist']),('leg',['upperleg01','lowerleg01','foot'])]:
        for side in ('L','R'):
            chain=v[[labels.index(b+'.'+side) for b in bones]]
            lengths=np.linalg.norm(np.diff(chain,axis=0),axis=1)
            out[tag+'_length_'+side]=float(sum(lengths))
            out[tag+'_upper_'+side],out[tag+'_lower_'+side]=map(float,lengths)
        out[tag+'_length']=(out[tag+'_length_L']+out[tag+'_length_R'])/2
    return out
def read(d):
    return {k:dict(**v['measures_cm'],**limbs(d,k)) for k,v in json.loads((d/'profiles.json').read_text()).items()}
def trial():
    d=c.fresh('Anny_25_measurement_response')
    print(d,flush=True)
    presets=dict(stock)
    for i,k in enumerate(axes):
        for side,f in [('low',-1),('high',1)]:
            delta=np.eye(8)[i]*f*(8 if not i else .45)
            presets[k+'_'+side]=modify(delta,k+' '+side)
    generate(d,presets)
    result=read(d)
    dump(d/'actual.json',result)
    for k,row in result.items():print(k,*(round(row[n],2) for n in axes))
if __name__=='__main__':trial()
