"""Check invariants of the generated wardrobe. No pass/fail fit thresholds."""
from pathlib import Path
import argparse
import csv
import numpy as np
from export import STYLES


def read(base):
    with base.with_suffix(".bin").open("rb") as f:
        n,b,m,k = map(int,np.fromfile(f,"<i4",4))
        start = np.fromfile(f,"<f4",n*3).reshape(n,3)
        f.seek(12*(b+m),1)
        tri = np.fromfile(f,"<i4",k*3).reshape(k,3)
        uv = np.fromfile(f,"<f4",k*6).reshape(k,3,2)
        assert not f.read(1)
    with base.with_suffix(".start").open("rb") as f:
        p = int(np.fromfile(f,"<i4",1)[0])
        pins = np.fromfile(f,"<i4",p)
        targets = np.fromfile(f,"<f4",p*1261*3).reshape(1261,p,3)
        rest = np.fromfile(f,"<f4",3*n).reshape(n,3)
        data = np.fromfile(f,"<f4")
        assert data.size==4*b and np.isfinite(data).all()
    assert len(np.unique(pins))==p and np.array_equal(targets[0],start[pins])
    assert np.isfinite(rest).all() and not np.array_equal(rest,start), base.name
    assert tri.min()==0 and tri.max()==n-1 and np.isfinite(uv).all()
    return n,tri,uv,pins


def check(root, movement):
    room = root/"Room"
    lines = set((room/"catalog.txt").read_text().splitlines())
    items = [*STYLES,"summer"]
    saved = {}
    for key in items:
        for body in "ABNO":
            name = f"basic_{key}_{body}"
            assert f"pair|{body}|{key}|{name}" in lines
            actual = read(room/name)
            if key=="summer":
                a,t,v,p = saved["crop"]
                b,u,w,q = saved["shorts"]
                saved[key] = a+b,np.vstack([t,u+a]),np.vstack([v,w]),np.r_[p,q+a]
            expected = saved.setdefault(key,actual)
            assert all(np.array_equal(x,y) for x,y in zip(expected,actual)), name
    print("32 checkpoints, fixed topology, UV and supports. Set reuses crop and shorts.")
    if movement:
        with movement.open() as f:
            rows = list(csv.DictReader(f))
        wanted = {(f"basic_{key}_A",case,i) for key in items
                  for case,end in [("lean",156),("walk",240)] for i in range(6,end+1,6)}
        got = {(r["item"],r["phase"],int(r["frame"])) for r in rows}
        assert got==wanted and len(rows)==len(got)
        print(len(got),"motion samples")


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("--movement",type=Path)
    args = p.parse_args()
    check(args.root,args.movement)
