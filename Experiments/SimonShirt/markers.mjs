import fs from 'node:fs'
import path from 'node:path'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
const [root,file,out]=process.argv.slice(2)
const {Simon}=await import(pathToFileURL(path.resolve(root,'node_modules/@freesewing/simon/src/index.mjs')))
const data=JSON.parse(fs.readFileSync(file))
const pattern=new Simon({measurements:{...data.measurements},sa:0,options:{chestEase:.2,waistEase:.25,hipsEase:.2}}).draft()
const result={}
for(const [name,curves] of Object.entries(data.parts)){
    const part=pattern.parts[0]['simon.'+name]
    for(const [key,curve] of Object.entries(curves)){
        const actual=part.paths[key].ops.map(o=>[o.type,...[o.cp1,o.cp2,o.to].filter(Boolean).map(p=>[p.x,p.y])])
        assert.equal(JSON.stringify(curve),JSON.stringify(actual))
    }
    result[name]={}
    if(name==="back")result.back.dart=part.paths.dart.ops.map(o=>[o.type,...[o.cp1,o.cp2,o.to].filter(Boolean).map(p=>[p.x,p.y])])
    for(const [k,p] of Object.entries(part.points))
        if(/^(button[0-9]+|cfNeck|cfHips|dartCenterIn|dartCenterOut|dartTop|dartBottom)$/.test(k))result[name][k]=[p.x,p.y]
}
for(const name of ['frontLeft','frontRight']){
    const p=result[name]
    p.extra=[0,(p.cfNeck[1]+p.button1[1])/2]
    assert(data.options.extraTopButton)
}
fs.writeFileSync(out,JSON.stringify(result,null,2))
console.log(result.frontLeft,result.back)
