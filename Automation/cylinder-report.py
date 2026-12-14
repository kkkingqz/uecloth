#!/usr/bin/env python3
"""Show measured, axisymmetric profiles, without interpolating between cases."""
import csv
import json
from pathlib import Path
import sys

folder = Path(sys.argv[1])
profiles = {}
with (folder / "rings.csv").open(newline="") as stream:
    for row in csv.DictReader(stream):
        key = "/".join(row[k] for k in ("sides", "return_gain", "step", "mode"))
        curve = profiles.setdefault(key, [])
        if int(row["z_cm"]) != len(curve):
            raise ValueError("Unexpected ring order")
        curve.append(float(row["skin_cm"]))
if len(profiles) != 48 or any(len(curve) != 21 for curve in profiles.values()):
    raise ValueError("Incomplete profiles")

template = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TRP · Оболочка под нагрузкой</title>
<style>
body{max-width:940px;background:#101b26;color:#edf3fa;font:16px/1.6 system-ui;margin:4vw auto;padding:0 4vw}
small{letter-spacing:2px;color:#79e2cb}h1{font-size:clamp(23px,4vw,39px);margin:6px 0 12px}
select{color:inherit;font:inherit;padding:6px;background:#203448;border-radius:6px;border:1px solid #43657c}
nav,aside{display:flex;flex-wrap:wrap;gap:12px 25px;margin:20px 0}
article{background:#192b3b;padding:2%;border-radius:12px}
svg{width:100%;display:block}p{color:#cddce7}b{font-weight:600}
</style>
<small>TRP · ОПЫТ С ЦИЛИНДРОМ</small><h1>Куда смещается оболочка при затяжке</h1>
<p>Вид сбоку. Радиус в каждом сечении измерен относительно его собственного значения до затяжки. Выше нуля поверхность сместилась наружу, ниже — внутрь.</p>
<nav>
<label>Этап <select id="stage"><option value="170">Затяжка</option><option value="250">Расширение</option><option value="420">После снятия</option></select></label>
<label>Возврат <select id="gain"><option value="0.05">0,05</option><option value="0.15">0,15</option></select></label>
<label>Вершин на кольцо <select id="sides"><option>48</option><option>24</option></select></label>
</nav>
<article>
<aside><b style="color:#ffbd74">Только возврат</b><b style="color:#b8a2ff">Постоянное давление</b><b style="color:#6ce1c9">Контроль объёма</b></aside>
Смещение по радиусу, мм
<svg viewBox="0 0 880 380"></svg>
<center>Расстояние вдоль цилиндра от центра полосы, см</center>
</article>
<p>Светлая область показывает ширину полосы. Точки — центры измерений на кольцах, линии соединяют соседние значения. Масштабы осей различаются. Это упрощённая модель без складок и скольжения.</p>
<script>
const data=__DATA__,modes=['return','pressure','volume'],colors=['#ffbd74','#b8a2ff','#6ce1c9'];
const x=i=>52+i*40,y=v=>151-12*v;
function render(){
 const get=id=>document.getElementById(id).value;
 const profile=(s,m)=>data[[get('sides'),get('gain'),s,m].join('/')];
 let html='<rect fill="#314959" x="372" y="12" width="160" height="326"/>';
 for(const v of [10,5,0,-5,-10,-15]){
  html+='<path stroke="'+(v?'#43566d':'#a4b8c8')+'" d="M52 '+y(v)+'H852"/><text fill="#cedeea" x="40" y="'+(y(v)+5)+'" text-anchor="end">'+v+'</text>';
 }
 for(let i=0;i<=20;i+=2)html+='<text x="'+x(i)+'" y="365" fill="#cedeea" text-anchor="middle">'+(i-10)+'</text>';
 modes.forEach((m,j)=>{
  const base=profile(60,m),a=profile(get('stage'),m).map((r,i)=>10*(r-base[i]));
  html+='<polyline stroke-width="2.5" stroke="'+colors[j]+'" fill="none" points="'+a.map((v,i)=>x(i)+','+y(v)).join(' ')+'"/>';
  a.forEach((v,i)=>html+='<circle r="4" fill="'+colors[j]+'" cx="'+x(i)+'" cy="'+y(v)+'"><title>'+v.toFixed(3)+' мм</title></circle>');
 });
 document.querySelector('svg').innerHTML=html;
}
document.querySelectorAll('select').forEach(e=>e.onchange=render);render();
</script></html>"""
path = folder / "report.html"
path.write_text(template.replace("__DATA__", json.dumps(profiles, allow_nan=False)), encoding="utf-8")
print(path)
