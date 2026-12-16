// Compare sampled positions after decoding and rendering with the original UE buffers.
import {readFileSync,openSync,readSync,closeSync,writeFileSync} from 'node:fs'
import vm from 'node:vm'
import assert from 'node:assert/strict'
const [first,second,folder]=process.argv.slice(2)
const source=p=>readFileSync(folder+'/review/'+p,'utf8')
function sample(root,key,frame,n) {
  const fd=openSync(root+'/'+key+'.bin','r')
  const buf=new Float32Array(n)
  assert.equal(readSync(fd,buf,0,4*n,4*n*frame),4*n)
  closeSync(fd)
  return buf
}
let actor,max=0,count=0
const context=vm.createContext({atob,loadFigure:(id,d)=>{actor=context.unpackFigure(d)}})
vm.runInContext(source('surface.js'),context)
for(const id of 'ABHNLOT') {
  vm.runInContext(source('data/'+id+'.js'),context)
  for(const f of [0,390,558,720,840,990,1116,1140,1260]) {
    actor.pose(f)
    const base=sample(second,id+'_pose',f,actor.base.length)
    for(let j=0;j<base.length;j++)max=Math.max(max,10*Math.abs(actor.base[j]-base[j]))
    for(const m of ['original','full','normal','gravity','inertia','instant','coarse','absolute']) {
      const ref=sample(m==='original'?first:second,id+'_'+(m==='original'?'full':m),f,actor.active.length*3)
      const x=actor.shape(m)
      for(let j=0;j<ref.length;j++) {
        const i=3*actor.active[Math.floor(j/3)]+j%3
        max=Math.max(max,10*Math.abs(x[i]-base[i]-ref[j]))
      }
      ++count
    }
    if(id==='A'&&[558,1116].includes(f)) {
      const img={width:480,height:560,data:new Uint8ClampedArray(480*560*4)}
      const view={marker:-1,zone:0,yaw:0,pitch:0,span:202,panX:0,panY:0,gain:1}
      const p=actor.draw(img,'full',view)
      console.log(f,p)
      assert.ok(Math.abs(p.mm-actor.draw(img,'full',{...view,gain:3}).mm)<.001)
      actor.draw(img,'full',view)
      writeFileSync(folder+'/frame'+f+'.rgba',img.data)
    }
  }
  console.log(id,max)
}
console.log(count,'sampled shapes; max coordinate difference (mm)',max)
assert.ok(max<.001)

// Exercise the player and its event handlers without a display server.
const nodes={}
class Element{
  constructor(){this.children=[];this.value='';this.clientWidth=440;this.clientHeight=460}
  add(option){if(!this.children.length)this.value=option.value;this.append(option)}
  append(child){this.children.push(child)}
  getContext(){return {canvas:this,createImageData:(width,height)=>({width,height,data:new Uint8ClampedArray(width*height*4)}),
    putImageData(){},beginPath(){},arc(){},stroke(){}}}
  remove(){}
}
const html=source('index.html')
for(const [,id] of html.matchAll(/ id="(\w+)"/g))nodes[id]=new Element()
nodes.rate.value='.25';nodes.gain.value='1'
let tick,now=0
const document={getElementById:id=>nodes[id],createElement:()=>new Element(),
  head:{append:script=>vm.runInContext(source(script.src),context)}}
Object.assign(context,{document,window:{},performance:{now:()=>now},requestAnimationFrame:fn=>tick=fn,
  Option:class{constructor(_,value){this.value=String(value)}}})
vm.runInContext(source('player.js'),context)
tick()
assert.equal(nodes.left.textContent,'0,00 мм')
assert.equal(nodes.right.textContent,'8,02 мм')
nodes.gain.onchange({target:{value:'3'}})
nodes.closeup.onclick()
tick()
assert.equal(nodes.right.textContent,'8,02 мм')
nodes.jumps.children.find(btn=>btn.textContent==="Сдвиг").onclick()
nodes.play.onclick()
now=800;tick()
assert.equal(nodes.frame.value,1116)
nodes.body.value='T';nodes.body.onchange();nodes.reset.onclick()
for(const {value} of nodes.mode.children){
  nodes.mode.value=value;nodes.mode.onchange();tick()
  assert.match(nodes.left.textContent,/^\d+,\d\d мм$/)
}
console.log('Player controls OK in simulated DOM')
