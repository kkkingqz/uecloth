'use strict'
const el=id=>document.getElementById(id)
const zones=['Грудь Л','Грудь П','Живот','Плечо Л','Плечо П','Бедро Л','Бедро П']
const options={pose:'Только поза',original:'Без опоры у локтя',gravity:'Только вес',inertia:'Только инерция',instant:'Без запаздывания',normal:'Только по нормали',coarse:'Один подшаг',absolute:'Повторный вес'}
for(const id of 'ABHNLOT')el('body').add(new Option(id,id))
zones.forEach((name,index)=>el('zone').add(new Option(name,index)))
for(const [mode,name] of Object.entries(options))el('mode').add(new Option(name,mode))
const view={gain:1,yaw:0,pitch:0,span:202,panX:0,panY:0,marker:-1,zone:0,fixed:true}
const panes=['a','b'].map(id=>el(id).getContext('2d',{alpha:false}))
let actor=null,playing=false,last=0,frame=1116,dirty=true
function draw(){
  if(!actor)return
  actor.pose(Math.floor(frame))
  panes.forEach((ctx,i)=>{
    const canvas=ctx.canvas
    const width=canvas.clientWidth,height=canvas.clientHeight
    if(!width||!height)return
    if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height}
    const img=ctx.createImageData(width,height)
    const p=actor.draw(img,i?'full':el('mode').value,view)
    ctx.putImageData(img,0,0)
    if(p.visible){
      ctx.beginPath();ctx.arc(p.x,p.y,5,0,Math.PI*2)
      ctx.lineWidth=4;ctx.strokeStyle='#183045';ctx.stroke()
      ctx.lineWidth=2;ctx.strokeStyle='#feffbf';ctx.stroke()
    }
    el(i?'right':'left').textContent=p.mm.toFixed(2).replace('.',',')+' мм'
  })
  const f=Math.floor(frame)
  el('frame').value=f
  el('time').textContent='№ '+f+'  ·  '+(f/60).toFixed(2).replace('.',',')+' с'
  dirty=false
}
function playback(on){
  if(on&&frame>=1260){frame=0;dirty=true}
  playing=on;last=performance.now()
  el('play').textContent=on?'Пауза':'Пуск'
}
function seek(f){
  playback(false);frame=Math.min(1260,Math.max(0,f));dirty=true
}
function tick(){
  if(playing&&actor){
    const now=performance.now(),before=Math.floor(frame)
    frame=Math.min(1260,frame+(now-last)*.06*Number(el('rate').value))
    last=now
    if(frame>=1260)playback(false)
    if(before!==Math.floor(frame))dirty=true
  }
  if(dirty)draw()
  requestAnimationFrame(tick)
}
function loadFigure(id,d){
  if(id!==el('body').value)return
  actor=unpackFigure(d);dirty=true
  el('message').textContent=''
}
function load(){
  playback(false);actor=null
  el('message').textContent='Загрузка…'
  const script=document.createElement('script')
  script.src='data/'+el('body').value+'.js'
  script.onload=()=>script.remove()
  script.onerror=()=>{el('message').textContent='Проверьте распаковку каталога data'}
  document.head.append(script)
}
el('body').onchange=load
el('play').onclick=()=>playback(!playing)
el('frame').oninput=e=>seek(Number(e.target.value))
el('mode').onchange=()=>{dirty=true}
el('gain').onchange=e=>{view.gain=Number(e.target.value);dirty=true}
el('fixed').onchange=e=>{view.fixed=e.target.checked;view.marker=-1;dirty=true}
el('zone').onchange=e=>{
  view.zone=Number(e.target.value)
  if(view.marker>=0)view.marker=view.zone
  dirty=true
}
el('closeup').onclick=()=>{
  el('fixed').checked=false
  Object.assign(view,{marker:view.zone,span:48,panX:0,panY:0,fixed:false});dirty=true
}
el('reset').onclick=()=>{
  Object.assign(view,{marker:-1,span:202,panX:0,panY:0,yaw:0,pitch:0});dirty=true
}
for(const [name,f] of [['Покой',0],['Медленный сгиб',300],['Быстрый сгиб',540],['Наклон',636],['Поворот',816],['Бедро',954],['Сдвиг',1104],['Пик',1116],['Стоп',1140]]){
  const btn=document.createElement('button')
  btn.textContent=name;btn.onclick=()=>seek(f)
  el('jumps').append(btn)
}
window.onkeydown=e=>{
  if(e.target.tagName==='SELECT'||e.altKey||e.ctrlKey)return
  if(e.code==='Space')playback(!playing)
  else if(e.code==='ArrowLeft'||e.code==='ArrowRight')seek(Math.floor(frame)+(e.code==='ArrowLeft'?-1:1))
  else return
  e.preventDefault()
}
window.onresize=()=>{dirty=true}
for(const {canvas} of panes){
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);e.preventDefault()}
  canvas.onpointermove=e=>{
    if(!canvas.hasPointerCapture(e.pointerId))return
    if(e.buttons&4){
      view.panX+=e.movementX*view.span/canvas.height
      view.panY-=e.movementY*view.span/canvas.height
    }else if(e.buttons&1){view.yaw-=.009*e.movementX;view.pitch+=.009*e.movementY}
    dirty=true
  }
  canvas.onwheel=e=>{
    e.preventDefault()
    const factor=Math.exp(e.deltaY*(e.deltaMode ? .04 : .001))
    if(Number.isFinite(view.span*factor)&&view.span*factor>0)view.span*=factor
    dirty=true
  }
}
load();requestAnimationFrame(tick)
