"""Package existing 2403 inputs and V11 display samples. No fit or solver execution."""
import json
from pathlib import Path
import shutil
import struct
import sys
import numpy as np

art = Path("Artifacts/VisualWardrobe")
old = next(art.glob("*_MakeHuman104_Pre_V11_Rig_Comparison"))
first = next(art.glob("*_V11_1_Anny_2403*"))
second = next(art.glob("*_V11_2_Anny_2403*"))
third = next(art.glob("*_V11_3_5_Anny_2403*"))
items = ["W09","W21","W44","W09_W21","W09_W44","W13"]
profiles = ["S","B","T","New1","New2"]

def put(fp, a, kind="<i4"):
    np.ascontiguousarray(a,dtype=kind).tofile(fp)

def motion(folder, body, pack, base, novel):
    m = base/"main/motion"
    prefix = (m/(body+".bin")).read_bytes()
    # The nine segments of the old route are already present, including whole.
    keys = (m/"clips.txt").read_text().splitlines()
    additions = {"trial":np.load(novel/"trial.npy")}
    if body in "BST":
        lib = Path("Artifacts/makehuman104/tissue")
        with (lib/(body+".bin")).open("rb") as f:
            version,nv,na,nj,nc = struct.unpack("<5i",f.read(20))
            if (version,nv,na)!=(2403,68558,26767):
                raise ValueError(body)
            f.seek(12*nv+137100*12+nv*12*5+nj*20+4*na+16*8+16*104*4*8+na*16*4+na*36,1)
            for name in (lib/"clips.txt").read_text().splitlines():
                n = struct.unpack("<i",f.read(4))[0]
                a = np.fromfile(f,"<f4",n*104*12).reshape(n,104,3,4)
                if name not in keys and name not in ("motion","roll"):
                    additions["lib_"+name] = a
    with (folder/(body+".bin")).open("wb") as f:
        f.write(prefix[:16]+struct.pack("<i",len(keys)+len(additions))+prefix[20:])
        for name,clip in additions.items():
            keys.append(name)
            put(f,[len(clip)])
            put(f,clip,"<f4")
    (folder/"profiles.txt").write_text(body+"\n")
    (folder/"clips.txt").write_text("\n".join(keys)+"\n")
    names = list(pack["labels"])
    with (folder/(body+".shoulder")).open("wb") as f:
        put(f,[2403,names.index("spine02")])
        for side in "LR":
            j = names.index("upperarm01."+side)
            put(f,[j,names.index("breast."+side)])
            put(f,pack["bone_heads_cm"][j],"<f8")

def outfit(folder, key, pkg, live):
    dest = folder/key
    dest.mkdir(exist_ok=True)
    if key!="W09":
        for name in ["fabric.txt","support.bin"]:
            shutil.copyfile(live/"room"/key/name, dest/name)
    a = np.load(pkg/("set_"+key+".npz"))
    layers = list(reversed(key.split("_")))
    with (dest/"fit.bin").open("wb") as f:
        put(f,[1201,len(a["ids"]),len(layers)])
        put(f,a["ids"])
        put(f,a["delta_mm"]*.001,"<f4")
        for name in layers:
            g = np.load(pkg/("item_"+name+".npz"))
            b = np.load(pkg/("fit_"+name+".npz"))
            uv = g["uv"]*.001
            put(f,[len(b["pin"]),len(uv),g["face_uv"].size,len(b["bind_indices"])])
            put(f,g["labels"])
            put(f,g["face_uv"])
            put(f,uv,"<f4")
            put(f,np.isin(g["panel"],["waistband","underband"]),"u1")
            put(f,b["bind_indptr"])
            put(f,b["bind_indices"])
            put(f,b["bind_data"],"<f4")
            put(f,a[name+"_offset_mm"]*.001,"<f4")
            mat = json.loads(str(g["material"]))
            put(f,[mat[k] for k in ("warp","weft","bias","bend","density_g_m2","damping","thickness_mm","friction")],"<f4")

def capture(dest,route,live,key):
    # 0.05 mm per signed unit. Keep both layers and the original warm-up.
    src = live/(key+"_fast0")
    skin,shown = [np.load(src/(k+".npy"),mmap_mode="r") for k in ("skin","shown")]
    path = dest/(route+".ref")
    with path.open("wb") as f:
        put(f,[1201,len(skin),skin.shape[1],shown.shape[1]])
        for x,y in zip(skin,shown,strict=True):
            z=np.rint(np.vstack((x,y))*20000)
            if not np.max(np.abs(z)) < 32768:
                raise ValueError(src)
            put(f,z,"<i2")

def export(dest):
    dest.mkdir(exist_ok=True,parents=True)
    for body in profiles:
        print(body,flush=True)
        root = dest/body
        root.mkdir(exist_ok=True)
        new = body.startswith("New")
        common = (first if new else old)/body
        trial = third/("combined" if new else "motion")/body/"live"
        shorts = (third/"oriented" if new else second/("raised" if body=="S" else "oriented"))/body
        head = "Anny_"+body+".bin"
        path = next(art.glob("*_Anny_CharacterGenerator/"+head)) if new else Path("Artifacts/makehuman104/head")/head
        shutil.copyfile(path,root/"head.bin")
        pack = np.load(common/"fit/package/body.npz")
        motion(root,body,pack,common/"live",trial)
        for key in items:
            print(body,key,flush=True)
            w13 = key=="W13"
            live = (third/"known"/body if new and w13 else (shorts if w13 else common))/"live"
            outfit(root,key,(shorts if w13 else common)/"fit/package",live)
            capture(root/key,"whole",live,key)
            if new==w13:
                capture(root/key,"trial",trial,key)
    (dest/"V12.txt").write_text("Anny 2403 / 60 Hz / V11 fast0\n")

if __name__=="__main__":
    export(Path(sys.argv[1]))
