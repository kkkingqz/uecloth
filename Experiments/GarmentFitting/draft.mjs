// FreeSewing 4.0.0. This step has no avatar input. All coordinates in mm.
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
import assert from 'node:assert/strict'
const [root, out] = process.argv.slice(2)
const load = name => import(pathToFileURL(path.resolve(root, 'node_modules/@freesewing', name, 'src/index.mjs')))
const { Teagan } = await load('teagan')
const { Simon } = await load('simon')
const { cisFemaleAdult: models } = await load('models')
fs.mkdirSync(out, {recursive: true})
const save = (name, data) => fs.writeFileSync(path.join(out,name), data)
save('sizes.json', JSON.stringify(models,null,2)+'\n')
const xy = p => {
  assert(Number.isFinite(p.x) && Number.isFinite(p.y))
  return [p.x,p.y]
}
function commands(curve) {
  return curve.ops.map(o => [o.type,...[o.cp1,o.cp2,o.to].filter(Boolean).map(xy)])
}
for(const [id, C, sizes, options] of [
  ['teagan',Teagan,[30,32,34],{sleeveLength:1,fitWaist:true,chestEase:.05,waistEase:.10,hipsEase:.18}],
  ['simon',Simon,[34],{chestEase:.20,waistEase:.25,hipsEase:.20}],
]) {
  for(const size of sizes) {
    const measurements = {...models[size]}
    const p = new C({measurements,sa:0,options:{...options}}).draft()
    const parts = {}
    for(const [name,part] of Object.entries(p.parts[0])) {
      if(!name.startsWith(id+'.') || !part.paths.seam) continue
      const lines = {}
      for(const [k,v] of Object.entries(part.paths)) {
        if(['seam','placketCut','pleats'].includes(k) || k.includes('grainline_line'))
          lines[k] = commands(v)
      }
      parts[name.split('.')[1]] = lines
    }
    const data = {id,size,unit:'mm',measurements,options:p.settings[0].options,parts}
    if(id==='teagan'){
      // Long version following Brian's wrist construction. Keep cap intact.
      const sleeve=structuredClone(parts.sleeve.seam)
      assert.equal(sleeve.map(x=>x[0][0]).join(''),'mllccccclc')
      const top=p.parts[0]['teagan.sleeve'].points.top.y
      const half=measurements.wrist*1.20/2
      const y=top+measurements.shoulderToWrist
      sleeve[0][1]=sleeve[8][1]=[-half,y]
      sleeve[1][1]=[half,y]
      data.long={sleeve,top,grain:[0,1],wristEase:.20}
    }
    save(id+size+'.json',JSON.stringify(data,null,2)+'\n')
    save(id+size+'.svg',p.render())
    console.log(id,size,Object.keys(parts).join(','))
  }
}
