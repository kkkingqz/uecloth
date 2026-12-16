"""Independent summary of a completed teagan_hem grid from sessions.py collect."""
import csv
from pathlib import Path
import json
import statistics
import sys

def report(session):
    runs = session["runs"]
    good = [r for r in runs if r.get("metrics")]
    print("measured",len(good),"attempted",len(runs))
    if not good:
        return
    for key in ("r50","r100","r200","r300","m300","f300","p300","x300","drift"):
        values = sorted((r["metrics"][key],r["id"]) for r in good)
        print(key,"min / id",values[0],"median",round(statistics.median(x for x,i in values),2),
              "max / id",values[-1])
    if len(sys.argv)>1:
        directory = Path(sys.argv[1])
        for index,lift in enumerate((50,100,200,300)):
            end = 420+150+90*index
            raw = []
            for r in good:
                with (directory/("case_%04d" % int(r["id"]))/"hem.csv").open() as f:
                    rows = list(csv.DictReader(f))
                raw.append(statistics.fmean(float(t["rear_mm"]) for t in rows[end-15:end]))
            print("from checkpoint",lift,min(raw),max(raw),"at least 200",sum(x>=200 for x in raw))
    for lift in (200,300):
        key = "r"+str(lift)
        for threshold in (200,300):
            print(key,">=",threshold,sum(r["metrics"][key]>=threshold for r in good))
    for axis,a,b in [("shirt","teagan32","teagan34"),("k",20,1000),("mu100",5,80),("support",0,2)]:
        pairs = {}
        for r in good:
            p = r["params"]
            match = tuple(sorted((k,v) for k,v in p.items() if k!=axis))
            pairs.setdefault(match,{})[p[axis]] = r["metrics"]
        for metric in ("r300","p300"):
            diff = [x[b][metric]-x[a][metric] for x in pairs.values() if a in x and b in x]
            if diff:
                print(axis,a,b,metric,len(diff), *(round(y,2) for y in (min(diff),statistics.median(diff),max(diff))))
    for r in good:
        print(r["id"], *[r["params"][k] for k in ("shirt","k","mu100","support")],
              *[r["metrics"][k] for k in ("r200","r300","m300","f300","p300","x300","drift")])

if __name__=="__main__":
    session, = json.load(sys.stdin)
    report(session)
