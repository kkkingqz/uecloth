const clips=[[0,F-1],[0,120],[120,260],[261,F-1],[366,F-1]];
const interval=()=>clips[$('clip').selectedIndex];
const startCamera={...camera},startPan={...pan};
const inputs=[];
function adjust(parent,key,title,min,max,step,hint){
 const local=typeof key==='number',root=document.createElement('div');
 root.className=local?'amp':'adjust';root.title=hint;
 const label=document.createElement(local?'button':'label');
 label.textContent=title;
 const field=document.createElement('input'),slider=document.createElement('input');
 slider.type='range';field.type='number';slider.id='param-'+key;
 if(local)label.onclick=()=>choose(key);else label.htmlFor=slider.id;
 const get=o=>local?o.amp[key]:o[key];
 function change(v,dragging=false){
  if(local)cfg.amp[key]=v;else cfg[key]=v;
  update(dragging)
 }
 for(const el of [slider,field]){
  Object.assign(el,{min,max,step});el.setAttribute('aria-label',title+(el===field?' числом':''));
 }
 slider.oninput=()=>change(slider.valueAsNumber,Boolean(source.material));
 slider.ondblclick=()=>change(get(best));
 field.onchange=()=>change(Number.isFinite(field.valueAsNumber)?clamp(field.valueAsNumber,min,max):get(cfg));
 field.onkeydown=e=>{if(e.key==='Enter')field.blur()};
 root.append(label,...(local?[slider,field]:[field,slider]));$(parent).append(root);
 inputs.push(()=>{
  slider.value=field.value=get(cfg);
  if(local)label.classList.toggle('chosen',zone===key);
  if(key==='gain')label.textContent='Инерция · разворот ×'+num(1+(cfg.gain-1)/4,2);
  if(key==='limit')slider.disabled=field.disabled=!cfg.cap;
 })
}
function pressed(el,on){el.setAttribute('aria-pressed',String(on))}
function tabs(id,i){Array.from($(id).children).forEach((b,j)=>pressed(b,i===j))}
function update(dragging=false){
 inputs.forEach(fn=>fn());
 for(const key of ['cap','knee'])$(key).checked=cfg[key];
 $('zone').selectedIndex=zone;$('side').selectedIndex=side;$('side').disabled=[1,4].includes(zone);
 $('offset').min=zone===10?-950:-220;$('offset').max=zone===10?950:220;
 const [lo,hi]=interval();Object.assign($('seek'),{min:lo,max:hi});
 f=clamp(f,lo,hi);
 recalc(dragging===true);paint()
}
function choose(i){
 zone=i;cut=zone===10?2:[0,2,9].includes(zone)?1:0;
 center();update()
}
function center(){pan={...startPan};$('offset').value=0}
function chart(){
 const [c,w,h]=canvas('line'),[a,b]=interval(),x=t=>(t-a)*w/(b-a);
 $('peak').parentElement.disabled=curvePending;
 if(curvePending){
  $('now').textContent=num(residual(f,cfg,factor,null,selected))+' мм';
  $('peak').textContent='…';
  c.fillStyle=blue;c.fillText('Обновление графика…',8,h/2+4);return
 }
 const peak=Math.max(...curve.subarray(a,b+1)),pts=[];
 for(let t=a;t<=b;t++){
  if(D.tail[t]){c.fillStyle='#1c2b41';c.fillRect(x(t),0,w/(b-a)+.5,h)}
  pts.push([x(t),h-4-(h-10)*curve[t]/Math.max(1,peak)])
 }
 path(c,pts,mint,1.6);
 path(c,[[x(f),0],[x(f),h]],amber,2);
 $('now').textContent=num(curve[f])+' мм';$('peak').textContent=num(peak)+' мм';
 $('chartLabel').textContent=labels[zone]+' · максимум смещения, мм · фон отмечает фазу затухания'
}
function paint(){
 calculate();updateExterior();drawBody(drawSection());chart();
 tabs('layers',layer);tabs('cuts',cut);pressed($('split'),split);pressed($('focus'),camera.focus);
 $('mm').textContent=$('offset').value+' мм';
 $('seek').value=f;
 $('phase').textContent=f<120?'Усадка':f<261?'Приседы':f<366?'Развороты':'Затухание';
 if(source.wardrobe)wardrobe.readout();
 $('frame').textContent='Кадр '+f+' / '+(F-1)+'　'+num(f/60,2)+' с';
}
let originTime,originFrame,request;
function tick(t){
 const [a,b]=interval(),elapsed=Math.floor((t-originTime)*.06*Number($('speed').value));
 let frame=originFrame+elapsed;
 if(frame>b&&!$('loop').checked){stop();f=b;paint();return}
 frame=a+(frame-a)%(b-a+1);
 if(frame!==f){f=frame;paint()}
 request=requestAnimationFrame(tick)
}
function stop(){cancelAnimationFrame(request);playing=false;$('play').textContent='▶ Пуск'}
function start(){
 const [a,b]=interval();if(f===b)f=a;
 originTime=performance.now();originFrame=f;playing=true;
 $('play').textContent='Ⅱ Пауза';request=requestAnimationFrame(tick)
}
function jump(n){stop();f=clamp(Math.round(n),...interval());paint()}
function drag(id,onmove){
 const el=$(id);el.onpointerdown=e=>{
  if(e.button>1)return;
  e.preventDefault();el.setPointerCapture(e.pointerId);
  let x=e.clientX,y=e.clientY;
  function move(p){onmove(p.clientX-x,p.clientY-y,e.button,p);x=p.clientX;y=p.clientY}
  el.onpointermove=move;el.onlostpointercapture=()=>{el.onpointermove=null};
  if(id==='line')move(e)
 }
}
function views(){
 ['body','section'].forEach((id,i)=>{
  $(id).onwheel=e=>{
   e.preventDefault();const obj=i?pan:camera;
   obj.zoom=clamp(obj.zoom*Math.exp(-e.deltaY*(e.deltaMode ? .04 : .0015)),.05,200);
   paint()
  };
  drag(id,(x,y,b)=>{
   const obj=i?pan:camera;
   if(i||b===1){obj.x+=x;obj.y+=y}
   else{camera.yaw+=x*.009;camera.tilt=clamp(camera.tilt+y*.009,-Math.PI/2,Math.PI/2)}
   paint()
  })
 });
 $('fit').onclick=$('body').ondblclick=()=>{camera={...startCamera};paint()};
 $('focus').onclick=()=>{camera={...camera,focus:!camera.focus,x:0,y:0,zoom:1};paint()};
 ['front','sideView','backView'].forEach((id,i)=>$(id).onclick=()=>{camera.yaw=i*Math.PI/2;camera.tilt=0;paint()});
 $('section').ondblclick=$('center').onclick=()=>{center();paint()};
 Array.from($('layers').children).forEach((b,i)=>b.onclick=()=>{layer=i;paint()});
 Array.from($('cuts').children).forEach((b,i)=>b.onclick=()=>{cut=i;center();paint()});
 $('zone').onchange=e=>choose(e.target.selectedIndex);
 $('side').onchange=e=>{side=e.target.selectedIndex;update()};
 $('offset').oninput=paint;
 $('split').onclick=()=>{
  split=!split;if(split)$('skin').checked=$('showRef').checked=true;
  pan={...startPan};paint()
 };
 for(const id of ['dense','plane','skin','core','showRef'])$(id).onchange=()=>{
  if(!$('skin').checked||!$('showRef').checked)split=false;
  paint()
 };
 $('ref').options[3].disabled=true;
 $('ref').onchange=()=>{$('showRef').checked=true;paint()};
 $('snapshot').onclick=()=>{
  snap=copy(cfg);$('ref').options[3].disabled=false;$('ref').selectedIndex=3;
  $('ref').onchange();toast('Вариант A сохранён для сравнения')
 };
 window.addEventListener('resize',()=>{if(document.body.dataset.ready==='1')paint()})
}
function inspect(i,t){
 stop();side=0;f=t;$('clip').selectedIndex=i===9?2:3;
 $('ref').selectedIndex=1;split=true;
 $('skin').checked=$('core').checked=$('showRef').checked=true;
 camera={...startCamera,focus:true,yaw:i===9?1.35:.33};layer=0;
 choose(i)
}
function timeline(){
 $('stats').onclick=e=>{if(e.target.closest('button')){const [a,b]=interval();jump(curve.indexOf(Math.max(...curve.subarray(a,b+1)),a))}};
 $('toKnee').onclick=()=>inspect(9,138);$('toArm').onclick=()=>inspect(8,276);
 $('play').onclick=()=>playing?stop():start();
 $('prev').onclick=()=>jump(f-1);$('next').onclick=()=>jump(f+1);
 $('seek').oninput=e=>jump(e.target.valueAsNumber);
 drag('line',(_,y,b,e)=>{
  const box=$('line').getBoundingClientRect(),[a,end]=interval();
  jump(a+(end-a)*(e.clientX-box.left)/box.width)
 });
 $('clip').onchange=()=>{stop();f=interval()[0];update()};
 $('speed').onchange=()=>{if(playing){stop();start()}};
 window.onkeydown=e=>{
  if(document.body.dataset.ready!=='1'||e.altKey||e.ctrlKey||e.metaKey||e.target.matches('input,select'))return;
  if(e.code==='Space')$('play').click();
  else if(e.code==='ArrowLeft')jump(f-1);
  else if(e.code==='ArrowRight')jump(f+1);
  else return;
  e.preventDefault()
 }
}
let timer;
function toast(msg){
 $('toast').hidden=false;$('toast').textContent=msg;
 clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,3500)
}
function files(){
 $('save').onclick=()=>{
  const obj={format:source.material?'TRP-SF7-2':'TRP-SF7-1',body:'Anny S',...cfg,view:{f,zone,side,cut,layer,offset:Number($('offset').value),clip:$('clip').selectedIndex}};
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));
  a.download='SF7_Anny_S_'+f+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)
 };
 $('load').onclick=()=>$('file').click();
 $('file').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  try{
   if(file.size>65536)throw Error();
   const o=JSON.parse(await file.text()),settings=validate(o),v=o.view;
   if((o.format!=='TRP-SF7-1'&&!(source.material&&o.format==='TRP-SF7-2'))||o.body!=='Anny S')throw Error();
   if(v){
    for(const [k,max] of Object.entries({f:F-1,zone:10,side:1,cut:2,layer:2,clip:4}))
     if(!Number.isInteger(v[k])||v[k]<0||v[k]>max)throw Error();
    if(!Number.isInteger(v.offset)||Math.abs(v.offset)>(v.zone===10?950:220))throw Error();
    ({f,zone,side,cut,layer}=v);$('clip').selectedIndex=v.clip;center();camera={...startCamera}
   }
   stop();cfg=settings;update();if(v){$('offset').value=v.offset;paint()}
   toast('Настройки загружены')
  }catch{toast('Нужен корректный JSON из SF7 Studio для Anny S')}
  finally{$('file').value=''}
 }
}
async function init(){
 if(!source.wardrobe)await decode();
 if(source.material)materialUI();
 labels.forEach(n=>$('zone').add(new Option(n)));
 adjust('primary','gain','Инерция',1,11,.1,'Усиление при приседе. При развороте усиление над единицей делится на четыре.');
 adjust('primary','tail','Затухание после остановки',0,.12,.001,'Демпфирование через 100 мс покоя. Увеличение быстрее гасит колебания.');
 adjust('limit','limit','Ограничение рук, мм',1,30,.1,'Плавно ограничивает смещение предплечий. У локтей допускает больший ход.');
 labels.slice(0,9).forEach((n,i)=>adjust('amplitudes',i,n,0,2.5,.01,'Множитель отклонения от скелетной позы. Нажмите на название, чтобы перейти к сечению.'));
 for(const k of ['knee','cap'])$(k).onchange=()=>{cfg[k]=$(k).checked;update()};
 $('ones').onclick=()=>{cfg.amp.fill(1);update()};
 $('preset').onchange=e=>{cfg=copy(presets[e.target.selectedIndex]);update()};
 $('reset').onclick=()=>{cfg=copy(best);$('ref').selectedIndex=0;split=false;$('skin').checked=$('showRef').checked=true;update()};
 views();timeline();
 if(source.wardrobe){await wardrobe.init();return}
 files();update();$('cover').hidden=true;document.body.dataset.ready='1'
}
init().catch(e=>{$('cover').textContent='Не удалось открыть модель. Используйте свежий Firefox или Chromium. '+e;console.error(e)});
