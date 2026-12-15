"""Headless JavaScriptCore smoke test for the embedded replay and depth buffer."""
import sys,base64,re
from pathlib import Path
import gi
gi.require_version('JavaScriptCore','4.1')
from gi.repository import JavaScriptCore as J
root=Path(sys.argv[1])
script=(root/'Anny-A-Forearm.html').read_text().split('<script>')[1].split('</script>')[0]
raw=base64.b64decode(re.search(r'atob\("([^"]+)"',script)[1],validate=True)
assert len(raw)==151*576*3*2*9
script=re.sub(r'Uint8Array.from\(atob.*?;\n','Uint8Array.from(atob(),x=>x.charCodeAt(0));\n',script)
prelude='''
const ui={},screen=[0,1,2].map(()=>({nextElementSibling:{},getContext(){return this},
createImageData(w,h){return {data:new Uint8ClampedArray(w*h*4)}},
putImageData(img){this.img=img.data},setLineDash(){},beginPath(){},stroke(){},lineTo(){}}));
const document={getElementById(id){return ui[id]||(ui[id]={value:0,checked:false,selectedIndex:0})},querySelectorAll(){return screen}};
document.getElementById("cuff").checked=true;
document.getElementById("time").value=90;
'''
ctx=J.Context.new()
def run(js):
    v=ctx.evaluate(js,-1)
    e=ctx.get_exception()
    if e:raise RuntimeError(e.report())
    return v.to_string()
run(prelude+'function atob(){return "'+''.join('\\x%02x'%n for n in raw)+'"}\n'+script)
for i in range(3):
    for t in [0,90,150]:
        run(f'el("size").selectedIndex={i};time.value={t};draw()')
        print(i,t,run('views.map(v=>v.nextElementSibling.textContent).join(" / ")'))
for show in ['true','false']:
    run('el("size").selectedIndex=0;time.value=90;el("cuff").checked='+show+';draw()')
    for i in range(3):
        buf=bytes.fromhex(run(f'Array.from(screen[{i}].img,b=>b.toString(16).padStart(2,"0")).join("")'))
        assert len(buf)==672*446*4 and buf[3::4].count(255)>85000
        (root/f'{show}-{i}.rgba').write_bytes(buf)
run('angle.value=-70;el("outline").checked=true;draw()')
