'use strict'
const el=id=>document.getElementById(id)
const cases={}
for(const k of 'ABMNOS')for(const prefix of ['','belt_'])for(const shape of ['narrow','flare']){
  cases[prefix+shape+'70_'+k]=k+' · '+(shape==='narrow'?'Узкая':'Клёш')+' 70 · '+(prefix?'Опора':'Свободно')
}
Object.assign(cases, {narrow82_A:'A · Узкая 82 · Свободно',flare82_A:'A · Клёш 82 · Свободно',low70_A:'A · Узкая 70 · Два подшага'})
Object.assign(cases,{post_narrow70_A:'A · Узкая 70 · После шага',post_flare70_A:'A · Клёш 70 · После шага'})
const tests=[
  ['Широкий шаг · опора','belt_narrow70_A','belt_flare70_A',4,675],
  ['Шаг · свободно','narrow70_A','flare70_A',0,375],
  ['Сползание · A','flare70_A','belt_flare70_A',5,840],
  ['Размер пояса','narrow70_A','narrow82_A',5,300],
  ['Подъём колена · S','belt_narrow70_S','belt_flare70_S',4,1074],
  ['Разведение ног · O','belt_narrow70_O','belt_flare70_O',3,915],
  ['Разные талии · M и N','narrow70_M','narrow70_N',1,300],
  ['Подшаги · 4 и 2','narrow70_A','low70_A',5,540],
  ['Способ крепления · узкая','post_narrow70_A','belt_narrow70_A',4,675],
  ['Способ крепления · клёш','post_flare70_A','belt_flare70_A',4,675]]
const names=['Общий вид','Пояс','Бёдра','Подол','Шаг сбоку','Вся траектория']
const stops=[0,30,180,300,360,375,405,540,660,675,705,840,915,960,1038,1074,1152,1260]
const phases=['Старт','Отпускание','Оседание','Покой','Шаг','Левая','Правая','Стоп','Широкий шаг','Левая','Правая','Стоп','В стороны','Стоп','Наклон','Колено','Возврат','Покой']
let frames=stops,movie=false,playing=false,last=0
function pause(){playing=false;el('play').textContent='Пуск'}
function mode(on){
  pause()
  movie=on
  frames=on?Array.from({length:321},(_,i)=>300+3*i):stops
  el('movie').textContent=on?'К сравнению поз':'Движение A · верх на опоре'
  el('play').disabled=!on
  el('mode').textContent=on?'A · 20 записанных состояний в секунду · загрузка двух серий':'Выбранные кадры'
  el('bar').max=frames.length-1
  for(const id of ['frame','left','right','preset'])el(id).disabled=on
}
for(const id of ['left','right'])for(const [k,title] of Object.entries(cases))el(id).add(new Option(title,k))
tests.forEach(([title],i)=>el('preset').add(new Option(title,i)))
el('preset').add(new Option('Свой выбор','manual'))
frames.forEach((f,i)=>el('frame').add(new Option(f+' · '+phases[i],i)))
const panes=['A','B'].map(k=>el(k).getContext('2d',{alpha:false}))
const view={}
let dirty=true,index=0
const visible=new Map(),loading=new Set()
function selected(){return movie?['play_narrow70_A','play_flare70_A']:[el('left').value,el('right').value]}
function loadCase(key,d){
  loading.delete(key)
  if(selected().includes(key))visible.set(key,decode(d))
  dirty=true
}
function select(){
  for(const k of visible.keys())if(!selected().includes(k))visible.delete(k)
  el('info').textContent='Загрузка…'
  for(const k of selected()){
    if(visible.has(k)||loading.has(k))continue
    loading.add(k)
    const tag=document.createElement('script')
    tag.src='data/'+k+'.js'
    tag.onload=()=>tag.remove()
    tag.onerror=()=>{loading.delete(k);el('info').textContent='Проверьте распаковку каталога data'}
    document.head.append(tag)
  }
  dirty=true
}
function focusOn(marker){
  Object.assign(view,{marker,span:[205,48,64,72,102,370][marker],yaw:marker===4 ? 1.23 : 0,pitch:0,panX:0,panY:0})
  Array.from(el('angles').children).forEach((btn,i)=>btn.className=i===marker?'chosen':'')
  dirty=true
}
names.forEach((name,i)=>{
  const btn=document.createElement('button')
  btn.textContent=name;btn.onclick=()=>focusOn(i)
  el('angles').append(btn)
})
function jump(i){index=Math.max(0,Math.min(i,frames.length-1));dirty=true}
function preset(){
  const t=tests[el('preset').value]
  if(!t)return
  el('left').value=t[1];el('right').value=t[2]
  focusOn(t[3]);jump(frames.indexOf(t[4]));select()
}
function draw(){
  el('info').textContent=''
  el('bar').value=index
  if(!movie)el('frame').value=index
  else el('mode').textContent='A · верх на опоре · 20 Гц'
  el('time').textContent='Кадр '+frames[index]+' · '+(frames[index]/60).toFixed(3).replace('.',',')+' с'
  for(const k of ['dress','map','grid'])view[k]=el(k).checked
  panes.forEach((ctx,j)=>{
    const c=ctx.canvas,w=c.clientWidth,h=c.clientHeight
    if(!w||!h)return
    if(c.width!==w||c.height!==h){c.width=w;c.height=h}
    const img=ctx.createImageData(w,h)
    const hit=visible.get(selected()[j]).draw(img,'fit',index,view)
    ctx.putImageData(img,0,0)
    el(j?'b':'a').textContent=('Пар '+hit[0]+' · внизу '+hit[1]+' · спуск '+hit[5].toFixed(1)+' мм').replace('.',',')
  })
}
function paint(now){
  if(playing&&now-last>=50&&selected().every(k=>visible.has(k))){
    last=now
    if(index===frames.length-1)pause()
    else jump(index+1)
  }
  if(dirty&&selected().every(k=>visible.has(k))){draw();dirty=false}
  requestAnimationFrame(paint)
}
el('movie').onclick=()=>{
  mode(!movie)
  if(!movie){el('preset').value='0';preset();return}
  el('left').value='belt_narrow70_A';el('right').value='belt_flare70_A'
  focusOn(4);jump(0);select()
}
el('play').onclick=()=>{
  if(playing)pause()
  else if(movie){if(index===frames.length-1)jump(0);playing=true;el('play').textContent='Пауза'}
}
el('preset').onchange=preset
for(const id of ['left','right'])el(id).onchange=()=>{el('preset').value='manual';select()}
for(const id of ['map','grid','dress'])el(id).onchange=()=>{dirty=true}
el('bar').oninput=()=>jump(+el('bar').value)
el('frame').onchange=()=>jump(+el('frame').value)
el('prev').onclick=()=>jump(index-1)
el('next').onclick=()=>jump(index+1)
window.onkeydown=e=>{
  if(e.target.tagName==='SELECT'||!['ArrowLeft','ArrowRight'].includes(e.code))return
  e.preventDefault();jump(index+(e.code==='ArrowLeft'?-1:1))
}
window.onresize=()=>{dirty=true}
for(const {canvas:c} of panes){
  c.onpointerdown=e=>{c.setPointerCapture(e.pointerId);e.preventDefault()}
  c.onpointermove=e=>{
    if(!c.hasPointerCapture(e.pointerId))return
    if(e.buttons&4){view.panX+=e.movementX*view.span/c.height;view.panY-=e.movementY*view.span/c.height}
    if(e.buttons&1){view.yaw-=.009*e.movementX;view.pitch+=.009*e.movementY}
    dirty=true
  }
  c.onwheel=e=>{
    e.preventDefault()
    const v=view.span*Math.exp(e.deltaY*(e.deltaMode ? .04 : .001))
    if(v>0&&Number.isFinite(v))view.span=v
    dirty=true
  }
}
preset();requestAnimationFrame(paint)
