"""Read Chaos snapshots. Report gap on transverse sections, not contact pressure."""
from pathlib import Path
import argparse
import base64
import csv
import json
import numpy as np

src = Path(__file__).resolve().parents[1]/"Experiments/Anny"
def radius_on(polygon, theta):
    n = len(polygon)
    angle = np.unwrap(np.arctan2(polygon[:, 0],polygon[:, 1]))
    edges = np.r_[angle,angle[0]+2*np.pi]
    if (np.diff(edges)<=0).any():
        raise ValueError("Folded contour")
    j = np.searchsorted(edges, (theta-angle[0])%(2*np.pi)+angle[0], side="right")-1
    p, q = polygon[j%n], polygon[(j+1)%n]
    dx,dz = (q-p).T
    return (p[:,0]*dz-p[:,1]*dx)/(np.sin(theta)*dz-np.cos(theta)*dx)


def min_gap(skin, cloth):
    gaps=[]
    for layer in cloth:
        y = layer[0,1]
        row = np.searchsorted(skin[:,0,1], y, side="right")
        row = max(1, min(row, len(skin)-1))
        a,b = skin[row-1:row+1]
        arm = a+(b-a)*((y-a[0,1])/(b[0,1]-a[0,1]))
        points = np.vstack([arm,layer])
        angles = np.arctan2(points[:,0],points[:,2])
        gaps.extend(radius_on(layer[:,::2],angles)-radius_on(arm[:,::2],angles))
    return min(gaps)*10


def edge_profile(y, mean, cloth):
    """Distances in mm from each cuff edge, using measured ring positions."""
    result = {}
    for label, offset in (("elbow", cloth[0,0,1]-y), ("shoulder", y-cloth[-1,0,1])):
        outside = np.flatnonzero(offset>0)
        if len(outside)==0:
            continue
        ordered = outside[np.argsort(offset[outside])]
        highest = ordered[np.argmax(mean[ordered])]
        if mean[highest] > 0:
            result[label+"_peak_at_mm"] = 10*offset[highest]
        for distance in (5,10):
            if offset[ordered[0]] <= distance/10 <= offset[ordered[-1]]:
                result[f"{label}_at_{distance}mm"] = np.interp(
                    distance/10, offset[ordered], mean[ordered])
    return result


def analyze(root, write=True):
    data = json.loads((root/"summary.json").read_text())
    n, ny = data["cols"], data["rows"]
    rest = data["cuff"]["rest_perimeter_cm"]
    trace = np.genfromtxt(root/"trace.csv", names=True, delimiter=",", dtype=None, encoding="utf8")
    table = []
    settings = dict(field.split("=",1)
                    for line in (root/"environment.txt").read_text().splitlines()
                    if line.startswith(("contact_gap_mm=", "volume_mode=", "skin_rows="))
                    for field in line.split())
    data["gap"] = float(settings["contact_gap_mm"])
    data["volume"] = settings.get("volume_mode","global")
    data["sigma"] = float(settings.get("sigma_mm",0))
    data["cycle"] = float(settings.get("cycle_cm",0))
    data["ramp"] = int(settings.get("ramp_steps",60))
    steps = (0,30,90,180)
    if data["cycle"]:
        steps += tuple(range(210,541,30))
    for name,shape in data["shapes"].items():
        frames = shape["frames"] = {}
        for mode in ("rigid","soft"):
            trial = name+"-"+mode
            rows = trace[trace["trial"]==trial]
            if not np.array_equal(rows["step"],np.arange(steps[-1]+1)):
                raise ValueError("Missing steps in "+trial)
            if data["cycle"]:
                shape.setdefault("center", {})[mode] = rows["center_mm"].round(6).tolist()
            for step in steps:
                coords = np.loadtxt(root/f"{trial}-{step:03}.csv",skiprows=1,delimiter=",")
                if not np.isfinite(coords).all() or len(coords)!=n*(ny+data["cuff"]["rows"]):
                    raise ValueError("Invalid snapshot")
                grid = coords.reshape(-1,n,3)
                arm,cloth = grid[:ny],grid[ny:]
                radius = np.linalg.norm(arm[:,:,[0,2]],axis=2)
                if step==0:
                    start = radius
                delta = (radius-start)*10
                mean = delta.mean(1)
                center = ny//2
                y = arm[:,0,1]
                above = y>cloth[-1,0,1]
                below = y<cloth[0,0,1]
                gap = min_gap(arm,cloth)
                if gap <= 0:
                    raise ValueError(f"{trial} {step} crossed contours, radial gap {gap} mm")
                rec = rows[step]
                circumference = np.linalg.norm(cloth-np.roll(cloth,1,axis=1),axis=2).sum(1).mean()
                if not np.isclose(circumference, rec["cuff_cm"]):
                    raise ValueError("Cuff length mismatch")
                target = rec["rest_cm"] if data["cycle"] else rest
                metrics = dict(target_cm=target,cuff_cm=circumference, strain_pct=100*(circumference/target-1),
                    mean_indent_mm=-mean[center], peak_indent_mm=-delta.min(),
                    bulge_above_mm=mean[above].max(initial=0),bulge_below_mm=mean[below].max(initial=0),
                    min_radial_mm=gap, volume_pct=rec["volume_change_pct"], max_step_mm=rec["max_step_mm"])
                metrics.update(edge_profile(y,mean,cloth))
                if data["cycle"]:
                    if not np.isclose(rec["center_mm"], -mean[center], atol=1e-5):
                        raise ValueError("Center shift mismatch")
                    if step==360:
                        for key, first in (("tighten",180),("release",360)):
                            change=rows["center_mm"][first:first+181]
                            half=(change[-1]-change[0])/2
                            if half!=0:
                                matches=np.flatnonzero((change-change[0])/half>=1.)
                                metrics[key+"_half_s"]=matches[0]/60
                        metrics["return_error_mm"]=abs(rows["center_mm"][540]-rows["center_mm"][180])
                        metrics["max_center_step_mm"]=abs(np.diff(rows["center_mm"][180:])).max()
                        metrics["max_particle_step_mm"]=rows["max_step_mm"][181:].max()
                entry = dict(trial=trial,step=step,**{k:round(float(v),5) for k,v in metrics.items()})
                table.append(entry)
                if data["cycle"] and step not in (0,180,210,240,360,390,420,540):
                    continue
                frames[f"{mode}-{step}"]=dict(metrics=entry,profile=mean.round(6).tolist(),radius=radius.round(6).ravel().tolist(),
                                       cloth=cloth[:,:,[0,2]].round(6).tolist())
                if step==180:
                    print(trial, "cuff cm, center mm, min gap mm, volume %:",
                          *(entry[k] for k in ("cuff_cm","mean_indent_mm","min_radial_mm","volume_pct")))

    if write:
        save_table(root/"measurements.csv", table)
    return data


def save_table(path, table):
    with path.open("w", newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(dict.fromkeys(k for row in table for k in row)))
        writer.writeheader()
        writer.writerows(table)


parser = argparse.ArgumentParser()
parser.add_argument("folders", nargs="+", type=Path)
parser.add_argument("--output",type=Path)
args = parser.parse_args()
root = args.output or args.folders[0]
root.mkdir(parents=True,exist_ok=True)
data = analyze(args.folders[0],len(args.folders)==1)
if len(args.folders)>1:
    runs = [analyze(p,False) for p in args.folders[1:]]
    if any((d["cycle"],d["cols"],d["cuff"]["width_cm"]) !=
           (data["cycle"],data["cols"],data["cuff"]["width_cm"]) for d in runs):
        raise ValueError("Comparison requires matching cycle target, angular sampling and width")
    data["others"]=runs
    save_table(root/"comparison.csv", [
        dict(skin_rows=d["rows"],ramp_steps=d["ramp"],rest_cm=d["cuff"]["rest_perimeter_cm"],gap_mm=d["gap"],volume=d["volume"],
             sigma_mm=d["sigma"] if d["volume"]!="global" else "",**f["metrics"])
        for d in [data,*runs] for shape in d["shapes"].values() for f in shape["frames"].values()])
html=(src/"arm.html").read_text().replace("@MODEL@",json.dumps(data,separators=(",",":")))
for key in ("BaseColor","Normal_DX","Roughness"):
    html=html.replace(f"@{key}@",base64.b64encode((src/"Materials"/f"T_Skin_{key}.png").read_bytes()).decode())
(root/("compare.html" if len(args.folders)>1 else "report.html")).write_text(html)
