"""Standalone visual comparison of Vulkan captures from separate UE runs."""

import base64
import json
from pathlib import Path
import sys

root, output = map(Path, sys.argv[1:])
shots = [
    ("squat", "Присед", 90),
    ("settled", "Стойка", 60),
    ("walk", "Шаг", 60),
    ("return", "Возврат", 180),
    ("seat", "Посадка", 84),
    ("fast", "Быстрый присед", 33),
    ("fold", "Складка", 105),
    ("spin", "Разворот", 111),
]


def png(case, key):
    image = (root / ("Screen" + case) / (key + ".png")).read_bytes()
    assert image.startswith(b"\x89PNG") and int.from_bytes(image[16:20], "big") == 1280
    return "data:image/png;base64," + base64.b64encode(image).decode("ascii")


data = [
    [title, i, *[png(case, key) for case in ("Reference", "FirmBlend", "Firm", "Blend", "Sharp")]]
    for key, title, i in shots
]
page = """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UE1.1 · Anny S / W49</title>
<style>
*{box-sizing:border-box}body{margin:auto;background:#0d1721;color:#f2f6fb;font:15px system-ui;max-width:1024px;padding:16px}
header,nav,footer,.tools{display:flex;align-items:center;justify-content:space-between;gap:9px;flex-wrap:wrap}
h1{font-size:20px;margin:4px 0}#frame{color:#81eed0}
nav{justify-content:flex-start;margin:14px auto}
button,select{background:#203246;color:inherit;border:0;border-radius:6px;padding:8px 11px;font:inherit;cursor:pointer}
button[aria-pressed=true]{background:#7ee5cf;color:#0a2330}button:hover{outline:1px solid #79dfc5}
main{margin:10px auto 0;position:relative;max-width:min(100%,76vh);background:black;aspect-ratio:1280/1080;overflow:hidden;--split:50%}
img{display:block;width:100%}main>*{position:absolute;inset:0}#left{clip-path:inset(0 calc(100% - var(--split)) 0 0)}
i{left:var(--split);width:1px;background:#9cfff1;pointer-events:none}
b{inset:12px auto auto 12px;color:#bdd2e9;pointer-events:none;font-size:13px}b:last-of-type{left:auto;right:12px;color:#70e1c8}
#drag{margin:0;width:100%;height:100%;cursor:ew-resize;opacity:0}#slide{width:100%;accent-color:#7ee5cf}
footer,p,summary{color:#b7c9d9;font-size:14px}details{padding:12px 0}summary{cursor:pointer;padding-bottom:12px}details img{max-width:800px;margin:auto}
</style>
<header><h1>UE1.1 · Anny S / Джинсовая юбка W49 · L</h1><span id="frame"></span></header>
<nav id="shots" aria-label="Поза"></nav>
<div class="tools"><label>Вариант справа <select id="mode">
<option value="3">Жёсткость 0,95 · переход 4 см</option>
<option value="4">Жёсткость 0,95 · резкая граница</option>
<option value="5">Жёсткость 0,35 · переход 4 см</option>
<option value="6">Жёсткость 0,35 · резкая граница</option>
</select></label><span>UE 5.9 · Vulkan · 60 Гц в записи</span></div>
<main id="scene"><img id="right" alt="Гибрид с Chaos"><img id="left" alt="Исходный расчёт Houdini"><i></i>
<b>Houdini</b><b>Houdini + Chaos</b><input id="drag" type="range" aria-label="Граница изображений" min="0" max="100" value="50" step="0.1"></main>
<input id="slide" type="range" aria-label="Сравнение" min="0" max="100" step="0.1" value="50">
<footer><span>Перетащите границу для сравнения силуэтов. Двойной щелчок вернёт её в центр.</span><span>1280 × 1080</span></footer>
<p>Тело и верх юбки взяты из совместного расчёта. Справа низ юбки движется под действием Chaos. В быстрых приседах и разворотах обратите внимание на заворот подола и складки у бёдер. Снимки сделаны в отдельных запусках редактора.</p>
<details><summary>Панель управления UE</summary><img alt="Панель и камера UE" src="PANEL"></details>
<script>
const shots=FRAMES, el=id=>document.getElementById(id);
let index=0;
function choose(i){
 index=i;
 const row=shots[i];
 el("frame").textContent=row[0]+" · кадр "+row[1]+" (от нуля)";
 el("left").src=row[2];
 el("right").src=row[Number(el("mode").value)];
 Array.from(el("shots").children).forEach((b,j)=>b.setAttribute("aria-pressed",String(j===i)));
}
shots.forEach(([title],i)=>{const b=document.createElement("button");b.textContent=title;b.onclick=()=>choose(i);el("shots").appendChild(b)});
el("mode").onchange=()=>choose(index);
function split(v){el("slide").value=el("drag").value=v;el("scene").style.setProperty("--split",v+"%")}
for(const id of ["drag","slide"]) el(id).oninput=e=>split(e.target.value);
el("drag").ondblclick=()=>split(50);
choose(0);
</script></html>"""
output.write_text(
    page.replace("PANEL", png("FirmBlend", "panel")).replace(
        "FRAMES", json.dumps(data, ensure_ascii=False)
    )
)
