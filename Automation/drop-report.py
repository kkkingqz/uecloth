#!/usr/bin/env python3
"""Build a self-contained plot from one G0-05 capture. No physics thresholds."""
import csv
import json
import math
from pathlib import Path
import sys


def read_capture(folder):
    config = json.loads((folder / "config.json").read_text())
    metrics = json.loads((folder / "metrics.json").read_text())
    with (folder / "frames.csv").open(newline="") as stream:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(stream)]
    if len(rows) != config["steps"] + 1 or metrics["samples"] != len(rows):
        raise ValueError("Inconsistent sample count")
    for i, row in enumerate(rows):
        if row["step"] != i or not all(map(math.isfinite, row.values())):
            raise ValueError(f"Invalid sample {i}")
        if i and row["time_s"] <= rows[i - 1]["time_s"]:
            raise ValueError(f"Non-increasing time at sample {i}")
    hit = next((i for i, row in enumerate(rows) if row["hit_floor"]), None)
    sleep = next((i for i, row in enumerate(rows)
                  if hit is not None and i >= hit and not row["awake"]), None)
    if (hit, sleep) != (metrics["first_hit_step"], metrics["first_sleep_step"]):
        raise ValueError("Events disagree with frames.csv")
    if metrics["final_z_cm"] != rows[-1]["z_cm"] or metrics["final_awake"] != bool(rows[-1]["awake"]):
        raise ValueError("Final sample disagrees with metrics.json")
    return rows, hit, sleep


def render(rows, hit, sleep):
    data = [[r[k] for k in ("time_s", "z_cm", "vz_cm_s", "x_cm", "y_cm", "awake")] for r in rows]
    return TEMPLATE.replace("__DATA__", json.dumps([data, hit, sleep], allow_nan=False))


TEMPLATE = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TRP · Падение куба</title>
<style>
body{margin:4vw auto;padding:0 4vw;max-width:940px;background:#101b26;color:#dfedf7;font:16px system-ui}
h1{margin:6px 0 18px;font-size:clamp(25px,4vw,40px)} small{letter-spacing:2px;color:#75d3c6}
section{padding:16px 20px;background:#1a2a3b;border-radius:12px;margin:14px 0}
svg,input{width:100%;display:block;accent-color:#75d3c6}svg{touch-action:pan-y}
button{font:inherit;color:inherit;background:#263e51;border:none;border-radius:8px;padding:9px 13px;margin:6px 8px 6px 0;cursor:pointer}
button:disabled{opacity:.55;cursor:default}p,output{font-variant-numeric:tabular-nums;line-height:1.7}output{display:block;margin-top:16px}
</style><small>TRP · G0-05 · CHAOS</small><h1>Падение куба</h1>
<div id="events"></div>
<section>Высота центра куба, см<svg viewBox="0 0 860 174"></svg></section>
<section>Вертикальная скорость, см/с<svg viewBox="0 0 860 174"></svg></section>
<input aria-label="Шаг симуляции" type="range" min="0" value="0" step="1">
<output></output>
<p>Перемещай ползунок или нажми на график. Координаты заданы относительно центра поверхности платформы.</p>
<script>
const [rows,hit,sleep]=__DATA__;
const slider=document.querySelector('input'),end=rows.length-1, charts=[];
slider.max=end;
const x=i=>70+770*rows[i][0]/rows[end][0];
const f=(v,n=2)=>v.toLocaleString('ru-RU',{minimumFractionDigits:n,maximumFractionDigits:n});
document.querySelectorAll('svg').forEach((svg,j)=>{
 const values=rows.map(r=>r[j+1]),lo=Math.min(0,...values),hi=Math.max(0,...values);
 const y=v=>134-118*(v-lo)/(hi-lo||1),color=j?'#ffa771':'#75d3c6';
 let html='';
 for(const v of new Set([lo,0,hi])){
  html+='<path stroke="#40566b" d="M70 '+y(v)+'H840"/><text fill="#bed0de" x="60" text-anchor="end" y="'+(y(v)+5)+'">'+f(v,0)+'</text>';
 }
 for(let k=0;k<=5;k++)html+='<text x="'+(70+154*k)+'" y="162" text-anchor="middle" fill="#bed0de">'+f(rows[end][0]*k/5,2)+' с</text>';
 for(const i of [hit,sleep])if(i!==null)html+='<path d="M'+x(i)+' 10V140" stroke="#93a7ba" stroke-dasharray="3 5"/>';
 svg.innerHTML=html+'<polyline points="'+values.map((v,i)=>x(i)+','+y(v)).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2.5"/><path stroke="white"/><circle r="5" fill="white"/>';
 charts.push(i=>{svg.lastChild.previousSibling.setAttribute('d','M'+x(i)+' 10V140');
 svg.lastChild.setAttribute('cx',x(i));svg.lastChild.setAttribute('cy',y(values[i]))});
 svg.onclick=e=>show(Math.round((e.offsetX*860/svg.clientWidth-70)*end/770));
});
function show(i){
 slider.value=i;i=+slider.value;charts.forEach(draw=>draw(i));
 const [t,z,v,x,y,a]=rows[i];
 document.querySelector('output').textContent='Шаг '+i+' / '+end+' · '+f(t,3)+' с · Z '+f(z)+' см · Vz '+f(v)+' см/с · X '+f(x)+' см · Y '+f(y)+' см · '+(a?'тело активно':'тело в покое');
}
for(const [label,i] of [['Начало',0],['Первый удар',hit],['Покой',sleep],['Конец',end]]){
 const b=document.createElement('button');b.disabled=i===null;b.onclick=()=>show(i);
 b.textContent=label+' · '+(i===null?'нет события':f(rows[i][0],3)+' с');document.getElementById('events').append(b)
}
slider.oninput=()=>show(slider.value);show(hit??0);
</script></html>"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: drop-report.py RUN_DIRECTORY")
    folder = Path(sys.argv[1])
    report = folder / "report.html"
    report.write_text(render(*read_capture(folder)), encoding="utf-8")
    print(report)
