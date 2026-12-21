"""V09.6.1 research package. No motion identifiers, solver histories or source paths."""
import re
import hashlib
import json
from pathlib import Path
import numpy as np

VERSION='TRP-dressing-1'
CODES=('W09','W21','W44')
SETS=('W09','W21','W44','W09_W21','W09_W44')
MAPS=('bind','back','near','follow','skin','cloth')

def valid_body(name):
    return isinstance(name,str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',name) is not None

def sha(file):
    with file.open('rb') as fp:
        return hashlib.file_digest(fp,'sha256').hexdigest()

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()

def store_maps(model,arr):
    for k in MAPS:
        m=getattr(model,k).tocsr()
        for a in ('data','indices','indptr','shape'):
            arr[k+'_'+a]=np.asarray(getattr(m,a))

def mapping(arr,k):
    from scipy.sparse import csr_matrix
    return csr_matrix(tuple(arr[k+'_'+a] for a in ('data','indices','indptr')),shape=tuple(arr[k+'_shape']))

def supported_sets(names):
    # Explicit allowlist. Never derive component paths from arbitrary index keys.
    for group in (SETS, ('W13',)):
        if set(names)==set(group):
            return group
    raise ValueError('unknown outfit list')


class Writer:
    def __init__(self,path):
        self.path=path
        self.files={}

    def add(self,name,data):
        path=self.path/(name+'.npz')
        with path.open('xb') as fp:
            np.savez_compressed(fp,**data)
        self.files[name]=sha(path)

    def finish(self,recipe,body="B",sets=SETS):
        index=dict(version=VERSION,body=body,size='L',units='mm',recipe=recipe,files=self.files)
        index['keys']={uid:key(self.files,uid,body) for uid in supported_sets(sets)}
        (self.path/'index.json').write_text(json.dumps(index,indent=2,sort_keys=True)+'\n')

def key(files,uid,body="B"):
    codes=uid.split('_')
    parts=['body','set_'+uid]+[role+'_'+code for code in codes for role in ('item','fit')]
    # Preserve historical B keys, bind every other variant to its profile.
    return digest([VERSION,uid if body=='B' else [body,uid],{k:files[k] for k in parts}])

class Package:
    def __init__(self,path):
        self.path=Path(path)
        self.index=json.loads((self.path/'index.json').read_text())
        self.body=self.index['body']
        if not valid_body(self.body) or (self.index['version'],self.index['size'],self.index['units'])!=(VERSION,'L','mm'):
            raise ValueError('unknown package')
        self.sets=supported_sets(self.index['keys'])
        self.files=self.index['files']
        self.loaded={}

    def get(self,name):
        if name not in self.loaded:
            p=self.path/(name+'.npz')
            if p.is_symlink() or sha(p)!=self.files[name]:
                raise ValueError('invalid package component '+name)
            with np.load(p,allow_pickle=False) as fp:
                data=dict(fp)
            for x in data.values():
                x.flags.writeable=False
            self.loaded[name]=data
        return self.loaded[name]

    def open(self,uid):
        if uid not in self.sets or key(self.files,uid,self.index['body'])!=self.index['keys'][uid]:
            raise ValueError('unsupported or stale outfit '+uid)
        body=self.get('body')
        layers=[(self.get('item_'+k),self.get('fit_'+k)) for k in uid.split('_')]
        return body,layers,self.get('set_'+uid)
