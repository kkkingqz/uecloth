"""Self-contained, local comparison of the static loading trials."""
from pathlib import Path
import csv,json,sys
import numpy as np

d=Path(sys.argv[1]).resolve()
groups={}
for group in ['gravity','repeat','joint','joint10','confirm']:
    cases={}
    for path in (d/group).glob('*.path'):
        root=Path(path.read_text().strip())
        for line in (root/'inputs.txt').read_text().splitlines():
            key=line.split()[0]
            cases[key]=root/key
    for r in csv.DictReader((d/(group+'.csv')).open()):
        p=cases[r['case']]
        fail=r['failed']
        n=int(r['last'])+1
        data=np.zeros((n,4),int)
        init=set()
        for before in [True,False]:
            name='before-limit-hits.csv' if before else ('partial-hits.csv' if fail else 'hits.csv')
            for line in (p/name).open():
                t,i,j=map(int,line.split(','))
                if i<26692<=j:
                    data[t,int(not before)]+=1
                elif not before and i>=26692:
                    data[t,2]+=1
                elif not before and j<26692:
                    if t==0:init.add((i,j))
                    if (i,j) not in init:data[t,3]+=1
        assert [(a>0).sum() for a in data[:,1:].T]==[int(r[k]) for k in ['cross_frames','self_frames','new_skin_frames']]
        label=('60/40' if group in ['joint','repeat','confirm'] else '60/10')+' · Anny '+r['body']
        mode=r['mode']
        mode={'Mask0':'Вес выключен','Mask1':'Вес кофты','Mask2':'Вес кожи','Mask3':'Вес обоих слоёв',
              'Fixed':'Только ткань','Yield':'Кожа и ткань','Spread':'Соседние вершины'}.get(mode,mode.replace('Run','Повтор ').replace('Check','Ткань · повтор '))
        groups.setdefault(label,[]).append([mode,data.tolist(),int(fail or 0)])
page='''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>TRP · Контакт при примерке</title>
<style>
body{margin:4vw auto;padding:0 20px;max-width:1050px;background:#101b24;color:#e4eef4;font:16px system-ui}p{line-height:1.55;color:#aec7d5}
h1{font-size:clamp(24px,4vw,36px)}select{padding:9px;border:1px solid #57778d;border-radius:6px;background:#1e3443;color:inherit;font:inherit}
label{display:inline-block;margin:5px 15px 5px 0}input{width:100%;accent-color:#6aded4}table{width:100%;border-collapse:collapse}td,th{text-align:right;padding:7px;border-bottom:1px solid #325162}td:first-child,th:first-child{text-align:left}th{font-size:13px;color:#a7c5d6}svg{width:100%;display:block}#view{min-width:630px}main{overflow:auto}b{color:#ffb981}small{color:#89c3be}
</style>
<small>TRP / 15 декабря 2026 / UE 5.9</small>
<h1>Кофта под действием веса</h1>
<p>Одна выкройка 80 см. Два числа обозначают допустимое растяжение поперёк и вдоль в процентах. Вес нарастает с шага 61 до 90. В первых четырёх строках для Anny A 60/10 меняется источник веса.</p>
<label>Материал и фигура <select id="scene"></select></label>
<label>Проверка <select id="mode"><option>Кофта и кожа до коррекции</option><option selected>Кофта и кожа после коррекции</option><option>Самопересечения кофты</option><option>Новые самопересечения кожи</option></select></label>
<p><span style="color:#58c7b5">■ Без пересечений</span>　<b>■ Есть пересечения</b>　<span style="color:#fa7695">× Остановка</span>　Серый участок означает отсутствие данных.</p>
<main><div id="view"><div id="plot"></div>
<label id="current" for="tick"></label><input id="tick" type="range" min="0" max="90" value="80">
<table><thead><tr><th>Вариант</th><th>Пар на шаге</th><th>Первое пересечение</th><th>Шагов с пересечениями</th><th>Последний принятый шаг</th></tr></thead><tbody id="rows"></tbody></table></div></main>
<p>Выберите шаг ползунком или нажмите на диаграмму. Самопересечения кожи сравниваются с исходной позой. Цвет показывает только выбранную проверку. Сравнение учитывает завершённые шаги, внутренние подшаги Chaos не записаны.</p>
<script>
const series=DATA, el=id=>document.getElementById(id);
for (let key of Object.keys(series))el('scene').add(new Option(key,key));
function draw(){
 let a=series[el('scene').value],k=el('mode').selectedIndex,t=+el('tick').value;
 let svg='<svg viewBox="0 0 1100 '+(50+40*a.length)+'" xmlns="http://www.w3.org/2000/svg" fill="#d8e5e9">';
 for(let i=0;i<=90;i+=10)svg+='<text x="'+(180+10*i)+'" y="18" text-anchor="middle">'+i+'</text>';
 let table='';
 a.forEach(([title,arr,end],r)=>{
 let y=32+r*40,count=0,first=null;
 svg+='<text x="0" y="'+(y+19)+'">'+title+'</text><rect fill="#293d49" x="175" y="'+y+'" width="910" height="26"/>';
 arr.forEach((v,i)=>{if(v[k]){count++;first??=i}
 svg+='<rect x="'+(175+i*10)+'" y="'+y+'" width="9" height="26" fill="'+(v[k]?'#ffb981':'#58c7b5')+'"><title>Шаг '+i+' · пар '+v[k]+'</title></rect>'});
 if(end)svg+='<text fill="#fa7695" font-size="22" x="'+(173+end*10)+'" y="'+(y+20)+'">×</text>';
 table+='<tr><td>'+title+'</td><td>'+(arr[t]?.[k]??'—')+'</td><td>'+(first??'—')+'</td><td>'+count+'</td><td>'+(arr.length-1)+'</td></tr>';
 });
 for(let [x,c] of [[785,'#a2c4ca'],[180+t*10,'white']])svg+='<path d="M'+x+' 25v'+(a.length*40)+'" stroke="'+c+'" stroke-width="2"/>';
 el('plot').innerHTML=svg+'</svg>';el('rows').innerHTML=table;
 el('current').textContent='Шаг '+t+' из 90';
}
el('plot').onclick=e=>{let r=el('plot').getBoundingClientRect();el('tick').value=Math.round(((e.clientX-r.left)/r.width*1100-180)/10);draw()};
for(let id of ['scene','mode','tick'])el(id).oninput=draw;draw();
</script></html>'''
(d/'steps.html').write_text(page.replace('DATA',json.dumps(groups,ensure_ascii=False,separators=(',',':'))))
