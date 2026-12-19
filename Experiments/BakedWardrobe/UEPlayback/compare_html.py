"""Self-contained inspection sheet using unmodified OptiX and Vulkan captures."""

import base64
import csv
import json
from pathlib import Path
import sys

blender, ue, dest = map(Path, sys.argv[1:])
labels = {"stand": "Стойка", "walk": "Шаг", "squat": "Приседание", "return": "Возврат"}
frames = []


def png(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


with (ue / "comparison.csv").open() as table:
    for row in csv.DictReader(table):
        k = row["shot"]
        caption = f"Совпадение силуэтов {float(row['silhouette_iou']) * 100:.2f} %".replace(".", ",")
        frames.append([labels[k], png(blender / (k + ".png")), png(ue / (k + ".png")), caption])
assert len(frames) == 4

page = """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UE1.0 · Anny S / W49</title>
<style>
*{box-sizing:border-box}body{margin:auto;background:#0c141e;color:#edf6ff;font:15px system-ui;max-width:1050px;padding:16px}
header,nav,footer{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
h1{font-size:20px;margin:4px 0}small{color:#77e3cb;font-size:14px}
nav{justify-content:flex-start;margin:14px auto}button{background:#1a2b40;color:inherit;border:0;border-radius:6px;padding:9px 13px;font:inherit;cursor:pointer}
button[aria-pressed=true]{background:#7ee5cf;color:#0a2330}button:hover{outline:1px solid #79dfc5}
main{margin:auto;position:relative;max-width:min(100%,80vh);background:#000;aspect-ratio:1280/1080;overflow:hidden;--split:50%}
img{display:block;width:100%}main>*{position:absolute;inset:0}#src{background:black;clip-path:inset(0 calc(100% - var(--split)) 0 0)}
i{left:var(--split);width:1px;background:#9cfff1;pointer-events:none}
b{inset:14px auto auto 14px;color:#bdd2e9;pointer-events:none;font-size:13px}b:last-of-type{left:auto;right:14px;color:#70e1c8}
#drag{margin:0;width:100%;height:100%;cursor:ew-resize;opacity:0}#slide{width:100%;accent-color:#7ee5cf}
footer,p{color:#aabed3;font-size:14px}details{padding:12px 0}summary{cursor:pointer;padding-bottom:12px}details img{max-width:800px;margin:auto}
</style>
<header><h1>UE1.0 · Anny S / W49 · L</h1><small id="metric"></small></header>
<nav id="shots" aria-label="Выбор позы"></nav>
<main id="scene"><img id="vulkan" alt="Unreal Engine"><img id="src" alt="Blender"><i></i>
<b>Blender · OptiX</b><b>UE 5.9 · Vulkan</b><input id="drag" type="range" aria-label="Граница изображений" min="0" max="100" value="50" step="0.1"></main>
<input id="slide" type="range" aria-label="Сравнение кадров" min="0" max="100" step="0.1" value="50">
<footer><span>Перетаскивайте границу. Двойной щелчок возвращает её в центр.</span><span>1280 × 1080 · 60 Гц в записи</span></footer>
<p>Обе поверхности воспроизводят один расчёт Houdini. В UE слабее контактные тени, особенно у пояса. Chaos Cloth пока выключен.</p>
<details><summary>Интерфейс примерочной UE</summary><img alt="Панель и камера UE" src="PANEL"></details>
<script>
const shots=FRAMES, get=id=>document.getElementById(id);
function choose(i){
 const [title,a,b,note]=shots[i];
 get('src').src=a;get('vulkan').src=b;get('metric').textContent=note;
 [...get('shots').children].forEach((button,j)=>button.setAttribute('aria-pressed',i===j));
}
shots.forEach(([title],i)=>{const button=document.createElement('button');button.textContent=title;button.onclick=()=>choose(i);get('shots').append(button)});
function split(x){get('scene').style.setProperty('--split',x+'%');get('drag').value=get('slide').value=x}
for(const k of ['drag','slide'])get(k).oninput=e=>split(e.target.value);
get('scene').ondblclick=()=>split(50);choose(0);
</script></html>"""
dest.write_text(
    page.replace("PANEL", png(ue / "panel.png")).replace(
        "FRAMES", json.dumps(frames, ensure_ascii=False)
    )
)
