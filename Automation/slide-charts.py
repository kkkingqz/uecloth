"""Build a standalone local reader for garment-sliding.py snapshots."""
from pathlib import Path
import json
import sys

records = {}
for root in map(Path,sys.argv[1:]):
    for line in (root/'inputs.txt').read_text().splitlines():
        name = line.split()[0]
        saved = json.loads((root/name/'sliding.json').read_text())
        assert saved['summary']['case']==name and name not in records
        records[name] = saved
print("""<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TRP · Движение ткани</title>
<style>
*{box-sizing:border-box}body{background:#f3f4f0;margin:auto;max-width:1080px;padding:4vw 3vw;font:16px/1.48 system-ui;color:#1b3037}
h1{letter-spacing:-.045em;line-height:1.08;font-size:clamp(30px,4vw,48px);margin:.4em 0}p{margin:.6em 0}small{color:#51646a}
section{background:white;border:1px solid #dce2dc;border-radius:14px;margin:20px 0;padding:16px}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:18px}
label{display:block;font-size:14px;font-weight:650}select{font:inherit;width:100%;padding:9px 4px;border:1px solid #ccd5d3;border-radius:6px;background:white;color:#142c33}
svg{display:block;width:100%;font:14px system-ui;fill:#5e6b72}input{width:100%;accent-color:#1b5062;cursor:pointer}
strong{font-size:24px;font-variant-numeric:tabular-nums}#info{font-size:14px;color:#526568}
.red{color:#a42136}.tag{font-size:12px;letter-spacing:.13em;font-weight:700}#phase{float:right}
</style>
<div class="tag">TRP &nbsp; / &nbsp; ANNY A &nbsp; / &nbsp; CHAOS CLOTH</div>
<h1>Как движется ткань</h1>
<p>Два расчёта одной анимации без гравитации. В названии указаны обхват кофты по груди, пределы растяжения поперёк и вдоль, трение и доля передачи движения руки.</p>
<section>
<div class="row">
<label style="color:#00756c">А<select id="one"></select></label>
<label style="color:#7640b1">Б<select id="two"></select></label>
</div>
<p><label>Измерение<select id="mode"></select></label></p>
<p id="info"></p>
<svg id="plot" viewBox="0 0 900 315" role="img" aria-label="Две траектории по шагам"></svg>
<input id="time" aria-label="Шаг движения" type="range" min="0" max="180" value="90">
<div><b id="step"></b><small id="phase"></small></div>
<div class="row" id="values"></div>
</section>
<p><b class="red">Красные отметки</b> под графиком показывают шаги с пересечением одежды и тела в расчётах А и Б. Самопересечения ткани учитываются отдельно. После первого прокола движение может быть недостоверным.</p>
<small>В обычном расчёте предел растяжения проверяется на каждом шаге. Режим «без ограничителя» служит только для диагностики. В нём показаны фактические превышения. Шаг 1/60 с. Положительный сдвиг направлен к локтю или вверх по корпусу.</small>
<script>
const runs = """+json.dumps(records,ensure_ascii=False,separators=(',',':'))+";")
print(r"""
const el=id=>document.getElementById(id), colors=['#00756c','#7640b1'];
const fields={
 cuff:'Центр манжеты относительно предплечья',skin:'Центр манжеты относительно кожи',
 outer_edge:'Наружный край манжеты',inner_edge:'Внутренний край манжеты',
 outer_upper:'Ткань выше локтя с наружной стороны',inner_upper:'Ткань выше локтя с внутренней стороны',
 outer:'Изменение длины ткани снаружи локтя',inner:'Изменение длины ткани внутри локтя',
 back:'Подъём низа кофты сзади', front:'Подъём низа кофты спереди'};
const note={Firm:'жёсткость рёбер 0,98',Coupled:'коррекция контакта',Iterations:'10 итераций',Repeat:'повтор',RepeatMid:'повтор'};
const fmt=(v,n=2)=>Number(v).toFixed(n).replace('.',',');
for(const [name,{summary:r}] of Object.entries(runs)){
 const item=note[name.split('-')[0]]||(r.limit=='observe'?'без ограничителя':'');
 const title=[fmt(r.width_cm,1)+' см',Math.round(r.across*100)+'/'+Math.round(r.along*100)+' %',fmt(r.friction),Math.round(r.carry*100)+' %',item].filter(Boolean).join(' · ');
 for(const id of ['one','two'])el(id).add(new Option(title,name));
}
el('one').value='Base-A-100-sport';el('two').value='Mid-A-100-length10';
for(const [k,title] of Object.entries(fields))el('mode').add(new Option(title,k));
function draw(){
 const mode=el('mode').value,hem=['back','front'].includes(mode),start=hem?90:450,t=+el('time').value;
 const records=['one','two'].map(id=>runs[el(id).value]),lines=records.map(r=>r.series[mode]);
 const all=lines.flat(),lo=Math.min(-.4,...all),hi=Math.max(.4,...all),pad=.08*(hi-lo);
 const X=i=>75+4.35*i,Y=v=>235-210*(v-lo+pad)/(hi-lo+2*pad);
 const label=(x,y,v)=>'<text x="'+x+'" y="'+y+'" text-anchor="middle">'+v+'</text>';
 let svg='<rect x="'+X(75)+'" y="20" height="220" width="'+(X(105)-X(75))+'" fill="#edf2ef"/>';
 for(const val of [lo,0,hi]){
   svg+='<path d="M75 '+Y(val)+'H858" stroke="'+(val?'#e0e6df':'#93aaa6')+'"/>';
   if(!val||Math.abs(Y(0)-Y(val))>18)svg+=label(35,Y(val)+5,fmt(val,1));
 }
 for(const i of [0,45,90,135,180])svg+=label(X(i),303,i+start);
 let text='';
 records.forEach(({summary:r,series:s},j)=>{
   const at=start+t,v=lines[j][t],pairs=s.pairs[at],prefix=j?'Б':'А';
   svg+='<polyline points="'+lines[j].map((v,i)=>X(i)+','+Y(v)).join(' ')+'" fill="none" stroke="'+colors[j]+'" stroke-width="3" '+(j?'stroke-dasharray="7 4"':'')+'/>';
   svg+=label(45,257+18*j,prefix);
   for(let i=0;i<=180;i++)if(s.pairs[start+i])svg+='<rect x="'+(X(i)-2)+'" y="'+(248+18*j)+'" width="4.5" height="10" fill="#ba3345"/>';
   if(v!=null)svg+='<circle cx="'+X(t)+'" cy="'+Y(v)+'" r="5" fill="'+colors[j]+'"/>';
   const invalid=r.over_cap_steps?'Превышение длины на '+r.over_cap_steps+' шагах. ':'';
   const cross=r.first_body!==''?'Первый прокол на шаге '+r.first_body+'.':'Пересечений с телом нет.';
   text+='<div><strong style="color:'+colors[j]+'">'+prefix+'  '+(v==null?'нет данных':fmt(v)+' мм')+'</strong>'+
   '<div>На шаге '+at+' пар с телом '+(pairs??'—')+', внутри ткани '+(s.folds[at]??'—')+'.</div>'+
   '<div class="'+(invalid||r.first_body!==''?'red':'')+'">'+invalid+cross+'</div></div>';
 });
 el('plot').innerHTML=svg+'<path d="M'+X(t)+' 20V279" stroke="#163540" stroke-width="1.3"/>';
 el('step').textContent='Шаг '+(start+t);
 el('phase').textContent=t<75?(hem?'Наклон':'Сгибание'):t<=105?'Удержание позы':'Возврат';
 el('values').innerHTML=text;
 el('info').textContent=hem?'Сдвиг средней части нижнего края относительно тех же точек кожи на тазу, мм.':
 (mode==='outer'||mode==='inner'?'Изменение длины пяти полос ткани от плечевой части рукава до манжеты, в среднем, мм.':
 'Продольное смещение относительно начала сгибания, мм. Плюс означает движение к локтю.');
}
for(const id of ['one','two','time','mode'])el(id).oninput=draw;
draw();
</script></html>""")
