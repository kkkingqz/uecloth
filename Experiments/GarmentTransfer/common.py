"""Small local experiment harness. Each successful step records wall time and child RSS."""
import csv
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

here=Path(__file__).resolve().parent
root=here.parents[1]
os.chdir(root)
art=root/'Artifacts/GarmentTransfer'
old=root/'Artifacts/GarmentFitting/2026-12-15_17-28-32-660187248Z_Stage1_Anny_A_Teagan_Simon'
modules=root/'Artifacts/GarmentFitting/2026-12-15_16-39-41Z_FreeSewing_sources'
fit=root/'Experiments/GarmentFitting'
stock=root/'Experiments/StockCloth'
hybrid=root/'Experiments/HybridCloth'
driver=root/'Source/TRPCylinder/Private/HybridCloth.cpp'
node=os.getenv('NODE',str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'))
def fresh(name):
    folder=art/(datetime.now(timezone.utc).strftime('%Y-%m-%d_%H-%M-%S-%fZ_')+name)
    folder.mkdir(parents=True)
    (folder/'series.md').write_bytes((here/'series.md').read_bytes())
    return folder

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def record(folder,name,seconds,rss,status):
    p=folder/'times.csv'
    new=not p.exists()
    with p.open('a') as f:
        w=csv.writer(f,lineterminator='\n')
        if new:w.writerow(['step','seconds','rss_mib','status'])
        w.writerow([name,round(seconds,6),round(rss,3),status])

def launch(folder,name,cmd,limit=300):
    folder.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    with (folder/(name+'.log')).open('w') as f:
        p=subprocess.Popen(['timeout','-k','5',str(limit),*cmd],stdout=f,stderr=subprocess.STDOUT)
        _,code,r=os.wait4(p.pid,0)
        p.returncode=os.waitstatus_to_exitcode(code)
    record(folder,name,time.monotonic()-start,r.ru_maxrss/1024,p.returncode)
    if p.returncode:raise RuntimeError(folder/(name+'.log'))

def blender(folder,name,script,*args,limit=300):
    launch(folder,name,[os.getenv('BLENDER','blender'),'-b','--factory-startup','-t','3','-noaudio',
                        '--python-exit-code','1','-P',script,'--python-expr',
                        'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)','--',*map(str,args)],limit)

def specialize(source,target,old_text,new_text):
    text=source.read_text()
    assert text.count(old_text)==1
    target.write_text(text.replace(old_text,new_text))

def avatar(folder,label):
    auto=root/'Automation'
    folder.mkdir(parents=True)
    # Only substitute the file containing the preset, keeping Anny's exporter unchanged.
    cfg=json.loads((root/'Experiments/Anny/women.json').read_text())
    cfg['profiles']['F']=json.loads((here/'F.json').read_text())
    (folder/'women.json').write_text(json.dumps(cfg))
    specialize(auto/'anny-women.py',folder/'generate.py', "exporter.SOURCE/'women.json'", "out/'women.json'")
    (folder/'anny-export.py').symlink_to(auto/'anny-export.py')
    launch(folder,'character',[sys.executable,'-c',
        'import sys,runpy;sys.path.insert(0,"Automation");sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0])',
        folder/'generate.py',folder,label],180)
    if label!='A':(folder/'A.npz').symlink_to(label+'.npz')
    assert sha(folder/'A.npz')==sha(folder/(label+'.npz'))

def dress(folder,av,drafts,size):
    blender(folder,'fit',fit/'fit.py',av,drafts,folder/'panels',size,18,120,'self_contact',0,'reference',1000,'ANGULAR')
