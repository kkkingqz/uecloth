// Check the offline page's data, view handlers and comparison math without a display.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {join} from 'node:path'
import vm from 'node:vm'
const [page,views]=process.argv.slice(2)
const html=readFileSync(page,'utf8')
const ids=Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m=>[m[1],{}]))
const buttons=[...html.matchAll(/data-view="([^"]+)"/g)].map(m=>({dataset:{view:m[1]},setAttribute(k,v){this[k]=v}}))
const tbody={},stage={classList:{toggle(key,on){this[key]=on}}}
for(const id of ['left','right'])Object.assign(ids[id],{options:[],add(x){this.options.push(x.value)}})
ids.second.style={}
ids.ratio.value=50
const env={Option:class {constructor(name,value){this.value=value}},document:{
    getElementById:k=>ids[k],querySelectorAll:q=>buttons,querySelector:q=>q==='tbody'?tbody:stage}}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],env)
assert.equal(buttons.length,3)
assert.deepEqual(ids.left.options,[...'ABCDEFGHIJKLMNOPQRST'])
assert.deepEqual(ids.left.options,ids.right.options)
for(const button of buttons){
    button.onclick()
    for(const k of ids.right.options){
        ids.right.value=k
        ids.right.onchange()
        const expected=readFileSync(join(views,k+'_'+button.dataset.view+'.png'))
        assert.deepEqual(Buffer.from(ids.second.src.split(',')[1],'base64'),expected)
        assert.equal(ids.key2.textContent,k)
        assert.equal(tbody.innerHTML.split('<tr>').length,9)
    }
}
ids.wide.onclick()
assert.equal(ids.key1.textContent,'S')
assert.equal(ids.key2.textContent,'T')
assert.match(tbody.innerHTML,/\+29,0/)
ids.overlay.checked=true
ids.overlay.onchange()
assert.equal(stage.classList.overlay,true)
for(const n of [0,40,100]){
    ids.ratio.value=n
    ids.ratio.oninput()
    assert.equal(ids.second.style.opacity,n/100)
}
ids.base.onclick()
assert.equal(ids.key1.textContent,'A')
ids.overlay.checked=false
ids.overlay.onchange()
assert.equal(ids.mix.hidden,true)
console.log('20 profiles, 60 exact images, table, comparison presets, overlay and slider OK')
