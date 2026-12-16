'use strict'
const el=id=>document.getElementById(id)
const cases={}
for(const k of 'ABHNLOT')cases['teagan32_'+k]='Teagan 32 · '+k
Object.assign(cases,{simon34_A:'Simon 34 · A',simon34_B:'Simon 34 · B',ease34_B:'Расширенная · B',frame34_B:'С опорой спереди · B',
  uncpl32_A:'Без усиления · A',low32_L:'Два подшага · L',flat32_L:'Прямой локоть · L'})
for(const key of ['teagan32_A','teagan32_H','teagan32_L','simon34_B'])cases[key+'_rest']=cases[key]+' из покоя'
const tests=[
  ['Сгиб локтя','teagan32_L','flat32_L',2,714],
  ['Сохранение и загрузка','teagan32_A','teagan32_A_rest',0,301],
  ['Продолжение Simon','simon34_B','simon34_B_rest',2,840],
  ['Зазор на груди','ease34_B','frame34_B',6,1116],
  ['Усиление пружин','teagan32_A','uncpl32_A',6,1116],
  ['Бюджет подшагов','teagan32_L','low32_L',2,558],
  ['Два фасона','teagan32_A','simon34_A',0,390],
  ['Две фигуры','teagan32_B','teagan32_T',0,840]]
const names=['Общий вид','Кисть','Локоть','Пройма','Горловина','Низ','Грудь']
const frames=[300,301,306,330,390,480,558,576,714,792,840,858,924,990,1104,1116,1140,1260]
const phases=['Покой','После загрузки','Через 100 мс','Начало сгиба','Медленный сгиб','Возврат','Быстрый сгиб','Возврат','Сгиб и наклон','Возврат','Сгиб и поворот','Поворот','Возврат','Бедро','Разгон','Боковое движение','Стоп','Финал']
for(const id of ['left','right'])for(const [k,title] of Object.entries(cases))el(id).add(new Option(title,k))
tests.forEach(([title],i)=>el('preset').add(new Option(title,i)))
el('preset').add(new Option('Свой выбор','manual'))
frames.forEach((f,i)=>el('frame').add(new Option(f+' · '+phases[i],i)))
const panes=['A','B'].map(k=>el(k).getContext('2d',{alpha:false}))
const view={}
let dirty=true,index=0
const visible=new Map(),loading=new Set()
function selected(){return [el('left').value,el('right').value]}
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
  Object.assign(view,{marker,span:[202,37,48,48,47,57,47][marker],yaw:marker===2 ? .56 : 0,pitch:0,panX:0,panY:0})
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
  el('frame').value=el('bar').value=index
  el('time').textContent='Кадр '+frames[index]+' · '+(frames[index]/60).toFixed(3).replace('.',',')+' с'
  for(const k of ['dress','map','grid'])view[k]=el(k).checked
  panes.forEach((ctx,j)=>{
    const c=ctx.canvas,w=c.clientWidth,h=c.clientHeight
    if(!w||!h)return
    if(c.width!==w||c.height!==h){c.width=w;c.height=h}
    const img=ctx.createImageData(w,h)
    const hit=visible.get(selected()[j]).draw(img,'fit',index,view)
    ctx.putImageData(img,0,0)
    el(j?'b':'a').textContent=('Пар '+hit[0]+' · у локтя '+hit[6]+' · '+hit[2].toFixed(2)+' мм').replace('.',',')
  })
}
function paint(){
  if(dirty&&selected().every(k=>visible.has(k))){draw();dirty=false}
  requestAnimationFrame(paint)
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
