"""Execute the bundled JS against a headless canvas and export the test framebuffers."""
import sys,base64,hashlib,re,json
from pathlib import Path
import gi
gi.require_version('JavaScriptCore','4.1')
from gi.repository import JavaScriptCore as J
root=Path(sys.argv[1])
live=(root/'Anny-A-Live.html').exists()
printed=live or (root/'Anny-A-Print.html').exists()
script=(root/('Anny-A-Live.html' if live else ('Anny-A-Print.html' if printed else 'Anny-A-Elbow.html'))).read_text().split('<script>')[1].split('</script>')[0]
meta=json.loads((root/'preview.json').read_text())
assert len(meta)==(12 if printed else 19)
for key,info in meta.items():
    block=script.split('tracks["'+key+'"]="',1)[1].split('";',1)[0]
    raw=base64.b64decode(block,validate=True)
    assert len(raw)==info['n']*6*301 and hashlib.sha256(raw).hexdigest()==info['sha256']
prelude='''
const ui={},screen=[0,1].map(()=>({nextElementSibling:{style:{}},getContext(){return this},
createImageData(w,h){return {data:new Uint8ClampedArray(w*h*4)}},
putImageData(img){this.img=img.data},addEventListener(){}}));
function Option(name,key){this.value=key}
function cancelAnimationFrame(){}
const document={getElementById(id){return ui[id]||(ui[id]={value:0,checked:false,add(){},querySelector(){return {}}})},querySelectorAll(){return screen},querySelector(){return {}}};
document.getElementById("cloth").checked=true;
document.getElementById("fit").value="sport";
document.getElementById("time").value=133;
const table="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
function atob(s){
  let r="",v=0,len=0;
  for(const c of s){
    v=(v<<6)|table.indexOf(c);len+=6;
    if(len>=8){len-=8;r+=String.fromCharCode((v>>len)&255)}
  }
  return r
}
function pixels(i){
  let s="";const a=screen[i].img;
  for(let j=0;j<a.length;j+=3){
    const v=(a[j]<<16)|(a[j+1]<<8)|a[j+2];
    s+=table[v>>18]+table[v>>12&63]+table[v>>6&63]+table[v&63]
  }
  return s
}
'''
ctx=J.Context.new()
def run(js):
    v=ctx.evaluate(js,-1)
    e=ctx.get_exception()
    if e:raise RuntimeError(e.report())
    return v.to_string()
run(prelude+script)
for key in meta:
    run('render(screen[0],"'+key+'",0);render(screen[0],"'+key+'",300)')
cases=[('fast','draw()'),('slow','el("slow").onclick()'),('external','el("external").onclick()'),
                 ('rest','el("rest").onclick()'),('skin','el("cloth").checked=false;el("grid").checked=true;yaw=0;draw()')]
if printed:
    cases=[('elbow','draw()'),('heat','el("print").value="strain";draw()'),
           ('stripe','el("print").value="bands";draw()'),('whole','el("print").value="check";el("reset").onclick()'),
           ('lines','el("print").value="lines";el("fast").onclick()')]
for name,cmd in cases:
    run(cmd)
    print(name,run('views.map(v=>v.nextElementSibling.textContent).join(" / ")'),flush=True)
    for i in range(2):
        buf=base64.b64decode(run('pixels('+str(i)+')'))
        assert len(buf)==780*536*4 and buf[3::4].count(255)>42000
        (root/f'{name}-{i}.rgba').write_bytes(buf)
run('yaw=.7;pitch=.2;zoom=1.4;fit.value="close";fit.oninput();el("reset").onclick()')
