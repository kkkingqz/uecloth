"""Persistent, content-addressed display clips. Solve only a requested active outfit."""
import json
import os
import re
import socket
import subprocess
import sys
import time
import traceback
from pathlib import Path
from functools import lru_cache
from library import session_groups, groups, original, parse, files_hash, digest, fingerprint, prior
from worker import atomic, solve

session_groups()
here=Path(__file__).resolve().parent

def sha(path):
    import hashlib
    with path.open('rb') as fp:
        return hashlib.file_digest(fp,'sha256').hexdigest()

def accept(path,checksum):
    return path.is_file() and sha(path)==checksum

def cached(store,wanted):
    if not wanted and (store/'latest').is_file():
        wanted=(store/'latest').read_text()
    if re.fullmatch('[0-9a-f]{64}',wanted or ''):
        path=store/wanted/'display.bin'
        if accept(path,wanted):
            return path
    return None

def publish(store,src,code):
    # Keep older generations addressable for explicit saves, even after a cold reset.
    dst=store/code
    dst.mkdir(parents=True,exist_ok=True)
    tmp=dst/'.pending'
    tmp.unlink(missing_ok=True)
    os.link(src,tmp)
    tmp.replace(dst/'display.bin')
    atomic(store/'latest',code)

class Session:
    def __init__(self,work):
        self.work=work
        self.catalog=work/'catalog'
        self.items=json.loads((self.catalog/'catalog.json').read_text())
        self.version=files_hash([here/x for x in ['wardrobe.py','underlayer.py','assets.py']]+
            [here.parent/'OutfitContact'/x for x in ['outfit.py','prepare.py','cover.py']])
        self.baselines={}

    @lru_cache(maxsize=None)
    def inputs(self,uid):
        src=self.catalog/uid
        room=src/'room'/uid
        baseline=room/'sf7.bin'
        paths=[baseline,room/'clips.txt',src/'panels.bin',src/'panels.txt',src/'fabrics.txt']
        from library import layers,patterns
        paths+=[patterns/c/'pattern.npz' for c in layers(uid)]
        if uid in groups:
            paths.extend([room/'support.bin',room/'fabric.txt'])
        actual=files_hash(paths)
        if actual!=self.items[uid]['sha']:
            raise ValueError('changed catalogue input '+uid)
        self.baselines[uid]=sha(baseline)
        return digest(self.version,actual,fingerprint(uid if uid in groups else uid[:5]+'_base'))

    def request(self,job,server):
        command=(job/'request').read_text()
        head,_,body=command.partition('\n')
        uid,mode,wanted=head.split('|')
        if uid not in self.items or mode not in ('apply','restart','equip'):
            raise ValueError(head)
        rows=parse(uid,body)
        key=digest(uid,self.inputs(uid),rows)
        atomic(job/'key',key)
        store=self.work/'cache'/key
        source=self.catalog/uid/'room'/uid/'sf7.bin'
        def finish(action,path,code,channel='ready'):
            atomic(job/'version',code)
            atomic(job/channel,action+'|'+str(path))
            print(job.name,uid,mode,action,key,code,flush=True)
        if mode!='restart':
            path=cached(store,wanted)
            if path:
                return finish('hit',path.parent,path.parent.name)
            if rows==original(uid) and mode=='equip' and (not wanted or wanted==self.baselines[uid]):
                return finish('source',source.parent,self.baselines[uid])
        if uid.endswith('_skin'):
            return finish('source',source.parent,self.baselines[uid])
        if uid.endswith('_inner'):
            dst=job/'inner'
            dst.mkdir()
            desc=dst/'rows.json'
            desc.write_text(json.dumps(rows))
            with (dst/'fit.log').open('w') as fp:
                subprocess.run([sys.executable,here/'underlayer.py',dst,uid[:5],desc],check=True,stdout=fp,stderr=subprocess.STDOUT)
            channel='ready'
        else:
            dst=job/groups[uid]
            solve(server,job,dst,uid,rows)
            channel='done'
        target=dst/'display.bin'
        if target.stat().st_size!=source.stat().st_size:
            raise ValueError('incomplete output')
        version=sha(target)
        publish(store,target,version)
        finish('done',dst,version,channel)

def run(work,run,mode):
    engine=Session(work)
    run.mkdir(parents=True)
    (run/'catalog').symlink_to(engine.catalog)
    (run/'fabrics.txt').symlink_to(engine.catalog/'W21_B_base/fabrics.txt')
    if mode!='play':
        (run/'checks.txt').write_text((here/(mode+'.txt')).read_text())
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(os.environ['TRP_FRAME_SOCKET'])
        server.listen(1)
        server.settimeout(150)
        for i in range(1,100000):
            job=run/str(i)
            while not (job/'request').exists():
                time.sleep(.02)
            try:
                engine.request(job,server)
            except Exception:
                traceback.print_exc()
                atomic(job/'error','previous fit retained')
                if mode!='play':
                    raise

if __name__=='__main__':
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
