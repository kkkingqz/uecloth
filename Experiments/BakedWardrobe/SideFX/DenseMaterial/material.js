// Mounted only by the DenseMaterial packer. The SF7-1 viewer can still be rebuilt.
function materialUI(){
 const settings=$('settings'),group=document.createElement('fieldset');
 group.id='material';
 settings.insertBefore(group,$('primary'));
 group.innerHTML='<div class="row"><strong>Мягкие ткани</strong><small>Шкала · 100 = базовый</small></div>';
 adjust('material','stretch','Растяжимость кожи',0,125,1,'0 — жёсткая мембрана. 100 — базовая. Выше 100 — прогноз для более эластичной кожи. Это индекс, а не предел удлинения.');
 adjust('material','mobility','Подвижность тканей',20,150,1,'Ход мягких опор при одинаковой нагрузке. Меньше — сильнее связь со скелетом. Расчёты при 40 и 100.');
 adjust('material','volume','Сохранение объёма',0,100,1,'Сопротивление изменению объёма. 0 — слабое давление. 100 — базовое давление. Действует на общую оболочку.');
 $('primary').classList.add('rule');
 const p=$('preset');
 for(const title of ['Плотная кожа','Жёсткие опоры','Слабое давление'])p.add(new Option(title),p.options.length-1);
 const metrics=document.createElement('div');
 metrics.className='row rule';
 metrics.innerHTML='<span title="95-й процентиль изменения длины рёбер выбранной области относительно той же позы без динамики">Удлинение P95　<output id="strain"></output></span><span title="Изменение замкнутого объёма тела относительно скелетной позы текущего кадра">Объём к позе　<output id="bodyVolume"></output></span><span title="Изменение объёма всего тела относительно исходной стойки на кадре 0">К стойке　<output id="restVolume"></output></span>';
 $('stats').after(metrics);
 const more=document.createElement('details');
 more.id='regional';more.innerHTML='<summary>Размах по 9 областям</summary>';
 $('zones').before(more);more.append($('zones'));
 document.querySelector('.brand').innerHTML='<b>TRP</b>　 /　 SF7　 ·　 ANNY S　 ·　 VELLUM ×5　 ·　 60 ГЦ';
 $('dense').parentElement.title='Плотная физика остаётся включённой. Флажок переключает детализацию показа.';
}
function materialStatus(c){
 if(c.amp.every(a=>a===0))return ['Скелетная поза','Все отклонения обнулены.',false];
 const fields=['gain','tail','knee','stretch','mobility','volume'];
 const id=presets.findIndex(p=>fields.every(k=>p[k]===c[k]));
 if(id<0)return ['Приближённый просмотр','Смешение откликов. Нужен новый расчёт Vellum для проверки контактов.',true];
 const raw=!c.cap&&c.amp.every(v=>v===1);
 const adjusted=c.cap&&c.limit===6&&c.amp.every(v=>v===1);
 return [raw?'Vellum · исходный расчёт':'Vellum + обработка',
 (raw?'Без ограничения рук.':adjusted?'Применён лимит рук 6 мм.':'Изменены смещения после расчёта.')+' Плотная сетка · 26 767 точек.',!(raw||adjusted)]
}
let areaKey,areaEdges;
const basePosition=new Float32Array(source.n*3),baseVolumes=new Map();
function volume6(vertices){
 const tri=D.highTri;
 let sum=0;
 for(let i=0;i<tri.length;i+=3){
  const a=tri[i]*3,b=tri[i+1]*3,c=tri[i+2]*3;
  sum+=vertices[a]*(vertices[b+1]*vertices[c+2]-vertices[b+2]*vertices[c+1])
       +vertices[a+1]*(vertices[b+2]*vertices[c]-vertices[b]*vertices[c+2])
       +vertices[a+2]*(vertices[b]*vertices[c+1]-vertices[b+1]*vertices[c]);
 }
 return sum
}
function materialMetrics(){
 const key=zone*2+side;
 if(key!==areaKey){
  const member=new Uint8Array(N),ids=[];
  for(const i of selected)member[D.live[i]]=1;
  for(let i=0;i<D.edges.length;i+=2){
   const a=D.edges[i],b=D.edges[i+1];
   if(member[a]&&member[b])ids.push(3*a,3*b)
  }
  areaEdges=new Uint32Array(ids);areaKey=key
 }
 const label=v=>Math.abs(v)<.005?'0,00 %':(v>0?'+':'')+num(v,2)+' %';
 positions(f,cfg,basePosition,true);
 const pose=2*D.poses[f]+Number(cfg.knee);
 if(!baseVolumes.has(pose))baseVolumes.set(pose,volume6(basePosition));
 if(!baseVolumes.has('rest')){
  const k=D.poses[0]*N*3,v=new Float32Array(N*3);
  for(let i=0;i<v.length;i++)v[i]=D.pose[k+i]*.05;
  baseVolumes.set('rest',volume6(v))
 }
 const vol=volume6(skin);
 $('bodyVolume').textContent=label(100*(vol/baseVolumes.get(pose)-1));
 $('restVolume').textContent=label(100*(vol/baseVolumes.get('rest')-1));
 function len2(v,a,b){return (v[a]-v[b])**2+(v[a+1]-v[b+1])**2+(v[a+2]-v[b+2])**2}
 const r=new Float32Array(areaEdges.length/2);
 let count=0;
 for(let i=0;i<areaEdges.length;i+=2){
  const a=areaEdges[i],b=areaEdges[i+1],d=len2(basePosition,a,b);
  if(d>0)r[count++]=Math.sqrt(len2(skin,a,b)/d)
 }
 const v=r.subarray(0,count).sort(),pos=.95*(count-1),k=Math.floor(pos);
 const pct=count?v[k]+(pos-k)*(v[Math.min(count-1,k+1)]-v[k]):1;
 $('strain').textContent=count?label(100*(pct-1)):'—'
}
