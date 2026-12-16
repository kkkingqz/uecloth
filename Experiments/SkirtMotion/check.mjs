// Run the offline UI using local data scripts, without a display server.
import {readFileSync,writeFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const root=process.argv[2]
const source=f=>readFileSync(root+'/review/'+f,'utf8')
const nodes={}
class Element{
  constructor(){this.children=[];this.value='';this.clientWidth=540;this.clientHeight=540;this.checked=true}
  add(option){if(!this.children.length)this.value=option.value;this.append(option)}
  append(o){this.children.push(o)}
  getContext(){return {canvas:this,createImageData:(width,height)=>({width,height,data:new Uint8ClampedArray(width*height*4)}),
    putImageData:img=>{this.img=img}}}
  remove(){}
}
for(const [,id] of source('index.html').matchAll(/ id="(\w+)"/g))nodes[id]=new Element()
let tick,receive
const document={getElementById:id=>nodes[id],createElement:()=>new Element(),
  head:{append:script=>Function('loadCase',source(script.src))(receive)}}
const start=Function('document','window','requestAnimationFrame','Option','listen',
  source('view.js')+'\nlisten(loadCase)\n'+source('player.js'))
start(document,{},cb=>tick=cb,class{constructor(_,value){this.value=String(value)}},fn=>receive=fn)
tick()
console.log(nodes.a.textContent,nodes.b.textContent)
for(const [i,name] of ['full','waist','hips','hem','side','wide'].entries()){
  nodes.angles.children[i].onclick();tick()
  for(const id of ['A','B'])writeFileSync(root+'/'+name+id+'.rgba',nodes[id].img.data)
}
if(process.argv[3]==='quick')process.exit()
for(let i=0;i<10;i++){
  nodes.preset.value=String(i);nodes.preset.onchange();tick()

}
assert.equal(nodes.left.children.length,29)
for(const {value} of nodes.left.children){
  nodes.left.value=value;nodes.left.onchange()
  for(let f=0;f<18;f++){
    nodes.bar.value=f;nodes.bar.oninput();tick()
    assert.ok(nodes.A.img.data.some((v,j)=>j%4===0&&v!==237))
    assert.match(nodes.a.textContent,/Пар \d+/)
  }
  console.log(value,18)
}
nodes.dress.checked=false;nodes.dress.onchange();tick()

nodes.dress.checked=true
nodes.movie.onclick();tick()
assert.equal(nodes.bar.max,320)
nodes.play.onclick()
for(let i=1;i<=320;i++){tick(i*60);assert.equal(nodes.bar.value,i)}
nodes.movie.onclick();tick()
assert.equal(nodes.bar.max,17)
console.log('movie',321)
