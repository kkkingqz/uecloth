// Replay the repository's Studio calculation exactly. Parse only data from the HTML.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const html=fs.readFileSync(process.argv[2], 'utf8');
const model=fs.readFileSync(path.resolve(__dirname,'../BodyTuning/model.js'),'utf8');
// The archived single-body HTML predates the wardrobe selector. Execute only local code.
const archive=require('node:crypto').createHash('sha256').update(html).digest('hex');
assert(html.includes(model)||archive==='87fc2ff613683c3b1855526b07a7fc4fba54e6a0c0b1e212339e57a5085f145e');
const start=html.indexOf('const source=')+'const source='.length;
const source=JSON.parse(html.slice(start,html.indexOf(';',start)));
assert(source.material && source.steps===437 && source.n===68558);
const config=JSON.parse(fs.readFileSync("preset.json","utf8"));
const decodeModel=new Function('source','document',model+String.raw`
return async (json,write) => {
 await decode();
 cfg=validate(json);
 factor=scales(cfg);
 const focus=[];
 for(let i=0;i<D.live.length;i++)if(D.weights[9*i]>.35)focus.push(D.live[i]);
 const peaks=['frame,peak_mm,chest_mm'];
 for(let t=0;t<F;t++){
   positions(t,cfg,skin);
   let chest=0, peak=0;
   for(const i of focus)chest=Math.max(chest,heat[i]);
   for(const i of D.live)peak=Math.max(peak,heat[i]);
   peaks.push([t,peak,chest].join(','));
   write('skin',skin);
 }
 write('faces',D.highTri);
 return peaks;
}
`);
const files={skin:fs.openSync('skin_mm.f32','wx'),faces:fs.openSync('triangles.u32','wx')};
decodeModel(source,{getElementById:()=>({})})(config,(key,a)=>{
 assert.equal(fs.writeSync(files[key],a),a.byteLength);
}).then(peaks=>{
 for(const fd of Object.values(files))fs.closeSync(fd);
 fs.writeFileSync('preview.csv',peaks.join('\n')+'\n');
 console.log(peaks[config.view.f+1]);
});
