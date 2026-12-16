'use strict'
const el=id=>document.getElementById(id)
for(const k of 'ABHNLOT')el('body').add(new Option(k,k))
for(const id of ['left','right']){
  for(const [k,name] of Object.entries({32:'Teagan 32',34:'Teagan 34',free:'Без одежды',band:'Полосы'}))
    el(id).add(new Option(name,k))
}
el('right').value='34'
const views=['Всё тело','Грудь','Живот','Плечо','Бедро','Локоть','Кисть','Пройма','Горловина','Низ']
views.forEach((name,i)=>el('focus').add(new Option(name,i-1)))
const phases={0:'Старт',300:'Покой',390:'Сгиб',480:'Возврат',558:'Быстрый сгиб',576:'Возврат',
  720:'Наклон',840:'Поворот',990:'Бедро',1104:'Разгон',1116:'Пик',1122:'Сдвиг',1139:'До остановки',
  1140:'Стоп',1146:'Через 100 мс',1157:'После остановки',1260:'Покой'}
const view={span:202,marker:-1,yaw:0,pitch:0,panX:0,panY:0}
const panes=['A','B'].map(k=>el(k).getContext('2d',{alpha:false}))
let scene,dirty=true,frame=390
function showFigure(k,data){
  if(k!==el('body').value)return
  scene=decode(data)
  el('bar').max=scene.frames.length-1
  if(!scene.frames.includes(frame))frame=390
  el('info').textContent=''
  dirty=true
}
function load(){
  el('info').textContent='Загрузка…';scene=null
  const tag=document.createElement('script')
  tag.src='data/'+el('body').value+'.js'
  tag.onload=()=>tag.remove()
  tag.onerror=()=>{el('info').textContent='Проверьте распаковку каталога data'}
  document.head.append(tag)
}
function draw(){
  for(const id of ['dress','grid','map'])view[id]=el(id).checked
  const i=scene.frames.indexOf(frame)
  el('bar').value=i
  el('frame').textContent='№ '+frame+' · '+(frame/60).toFixed(2).replace('.',',')+' с · '+(phases[frame]||'Прокол')
  panes.forEach((ctx,j)=>{
    const c=ctx.canvas,w=c.clientWidth,h=c.clientHeight
    if(!(w&&h))return
    if(w!==c.width||h!==c.height){c.width=w;c.height=h}
    const image=ctx.createImageData(w,h)
    const hit=scene.draw(image,el(j?'right':'left').value,i,view)
    ctx.putImageData(image,0,0)
    el(j?'b':'a').textContent=hit?('Пар '+hit[0]+' · '+hit[1].toFixed(1)+' см² · '+hit[2].toFixed(2)+' мм').replaceAll('.',','):'Контроль'
  })
}
function paint(){
  if(scene&&dirty){draw();dirty=false}
  requestAnimationFrame(paint)
}
function seek(step){
  if(!scene)return
  frame=scene.frames[Math.max(0,Math.min(scene.frames.length-1,scene.frames.indexOf(frame)+step))]
  dirty=true
}
el('body').onchange=load
for(const id of ['left','right','map','grid','dress'])el(id).onchange=()=>{dirty=true}
el('focus').onchange=()=>{
  const marker=Number(el('focus').value)
  Object.assign(view,{marker,span:marker<0?202:48,panX:0,panY:0})
  dirty=true
}
el('reset').onclick=()=>{el('focus').value='-1';view.yaw=view.pitch=0;el('focus').onchange()}
el('bar').oninput=()=>{if(scene){frame=scene.frames[+el('bar').value];dirty=true}}
el('prev').onclick=()=>seek(-1)
el('next').onclick=()=>seek(1)
window.onkeydown=e=>{
  if(e.target.tagName==='SELECT'||!['ArrowLeft','ArrowRight'].includes(e.code))return
  e.preventDefault();seek(e.code==='ArrowLeft'?-1:1)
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
load();requestAnimationFrame(paint)
