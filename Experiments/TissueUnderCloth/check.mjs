import vm from 'node:vm'
import {readFileSync,writeFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const root=process.argv[2]
const source=f=>readFileSync(root+'/review/'+f,'utf8')
const nodes={}
class Element{
  constructor(){this.children=[];this.value='';this.clientWidth=480;this.clientHeight=560;this.checked=true}
  add(option){if(!this.children.length)this.value=option.value;this.children.push(option)}
  getContext(){return {canvas:this,createImageData:(width,height)=>({width,height,data:new Uint8ClampedArray(width*height*4)}),
    putImageData:img=>{this.img=img}}}
  remove(){}
}
for(const [,id] of source('index.html').matchAll(/ id="(\w+)"/g))nodes[id]=new Element()
let tick
const document={getElementById:id=>nodes[id],createElement:()=>new Element(),
  head:{append:script=>vm.runInContext(source(script.src),ctx)}}
const ctx=vm.createContext({atob,Math,Float32Array,Uint16Array,Uint8Array,Uint32Array,document,window:{},requestAnimationFrame:cb=>tick=cb,
  Option:class{constructor(_,value){this.value=String(value)}}})
vm.runInContext(source('view.js'),ctx)
vm.runInContext(source('player.js'),ctx)
tick()
console.log(nodes.a.textContent,nodes.b.textContent)
assert.match(nodes.a.textContent,/Пар 139 /)
writeFileSync(root+'/pose.rgba',nodes.A.img.data)
nodes.focus.value='4';nodes.focus.onchange();tick()
writeFileSync(root+'/elbow.rgba',nodes.A.img.data)
for(const key of process.argv[3]||'ABHNLOT'){
  nodes.body.value=key;nodes.body.onchange();nodes.reset.onclick()
  nodes.bar.value=0;nodes.bar.oninput()
  for(let i=0;i<=nodes.bar.max;i++){
    tick()
    assert.ok(nodes.A.img.data.some((v,j)=>j%4===0&&v!==237))
    if(i===0)assert.match(nodes.a.textContent,/Пар 0 /)
    nodes.next.onclick()
  }
  nodes.left.value='free';nodes.right.value='band';nodes.left.onchange();tick()
  nodes.left.value='32';nodes.right.value='34'
  console.log(key,nodes.bar.max+1)
}
