const $=id=>document.getElementById(id),clamp=(x,l,h)=>Math.max(l,Math.min(h,x)),num=(v,d=1)=>v.toFixed(d).replace('.',',');
const D={},N=source.n,C=source.nc;
let F=source.steps;
const labels=['Грудь','Живот','Ягодицы','Бока','Спина','Бёдра','Голени','Плечи','Предплечья','Колени','Всё тело'];
const best={gain:9,tail:.06,knee:true,cap:true,limit:6,amp:Array(9).fill(1)};
if(source.material)Object.assign(best,{stretch:100,mobility:100,volume:100});
const presets=[best,{...best,knee:false,cap:false},{...best,gain:1},{...best,tail:0},{...best,amp:Array(9).fill(0)}];
if(source.material)presets.push({...best,stretch:0},{...best,mobility:40},{...best,volume:0});
const copy=o=>JSON.parse(JSON.stringify(o));
let cfg=copy(best),snap=null,zone=0,side=0,cut=1,layer=0,f=120,split=false,playing=false;
const refCore=new Float32Array(C*3),ref=new Float32Array(N*3),skin=new Float32Array(N*3),core=new Float32Array(C*3),heat=new Float32Array(N);
let factor,selected,curve,plane;
async function decode(){
 for(const key of Object.keys(source.blobs)){
  if(source.material)$('cover').textContent='Распаковка расчётов Vellum · '+(Object.keys(D).length+1)+' / '+source.blocks;
  const s=atob(source.blobs[key]),bytes=new Uint8Array(s.length);
  for(let i=0;i<s.length;i++)bytes[i]=s.charCodeAt(i);
  delete source.blobs[key];
  const raw=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const A=['start','highTri'].includes(key)||(source.material&&['live','edges'].includes(key))?Uint32Array:['blend','weights','frames','mask'].includes(key)?Float32Array:['control','live','tri','innerTri','poses','tail'].includes(key)?Uint16Array:Int16Array;
  const a=D[key]=new A(raw);
  const stride=key==='pose'?N*3:key==='inner'?C*3:['knees','gated','natural','long','stiff','firm','compress'].includes(key)?D.live.length*3:0;
  if(stride&&source.material){
   const low=new Uint8Array(raw).slice(0,a.length),high=new Uint8Array(raw,a.length);
   for(let i=0;i<a.length;i++)a[i]=low[i]|(high[i]<<8)
  }
  if(stride)for(let i=stride;i<a.length;i++)a[i]+=a[i-stride];
 }
 factor=new Float32Array(D.live.length);
}
function validate(o){
 const finite=(v,l,h)=>Number.isFinite(v)&&v>=l&&v<=h;
 if(source.material&&o?.format==='TRP-SF7-1')o={...o,stretch:100,mobility:100,volume:100};
 if(source.material&&(!finite(o?.stretch,0,125)||!finite(o?.mobility,20,150)||!finite(o?.volume,0,100)))throw Error();
 if(!o||!finite(o.gain,1,11)||!finite(o.tail,0,.12)||!finite(o.limit,1,30)||typeof o.knee!=='boolean'||typeof o.cap!=='boolean'||!Array.isArray(o.amp)||o.amp.length!==9||!o.amp.every(v=>finite(v,0,2.5)))throw Error('Некорректные параметры SF7 Studio');
 return Object.fromEntries(Object.keys(best).map(k=>[k,o[k]]));
}
function scales(c){
 const out=new Float32Array(D.live.length);
 for(let i=0;i<out.length;i++)for(let j=0;j<9;j++)out[i]+=D.weights[i*9+j]*c.amp[j];
 return out;
}
function eligible(){
 selected=[];
 const sign=side?-1:1;
 for(let i=0;i<D.live.length;i++){
  const k=D.poses[0]*N*3+D.live[i]*3;
  const x=D.pose[k]/20,y=D.pose[k+1]/20,z=D.pose[k+2]/20;
  if(zone===10){selected.push(i);continue}
  if(![1,4].includes(zone)&&x*sign<0)continue;
  if(zone===9){
   const offset=(18+side)*F*12;
   if(Math.hypot(x-(source.wardrobe?D.frames[offset]+35*sign:130*sign),
      y-(source.wardrobe?D.frames[offset+1]:-46),z-(source.wardrobe?D.frames[offset+2]:-350))<140)selected.push(i)
  }else if(D.weights[i*9+zone]>.35)selected.push(i)
 }
}
// Additive differences between measured trajectories. The post-bake controls are applied last.
function residual(t,c,s,out,subset=null){
 const L=D.live.length,offset=t*L*3,A=(9-c.gain)/8,B=1-c.tail/.06,H=c.knee?0:1;
 const S=source.material?(100-c.stretch)/100:0,M=source.material?(100-c.mobility)/60:0,P=source.material?(100-c.volume)/100:0;
 let peak=0;
 const count=subset?subset.length:L;
 for(let j=0;j<count;j++){
  const i=subset?subset[j]:j,k=offset+i*3,w=s[i]*.05;
  let x=w*D.knees[k],y=w*D.knees[k+1],z=w*D.knees[k+2];
  if(D.natural){
   x=w*(D.knees[k]+A*D.natural[k]+B*D.long[k]+H*D.gated[k]);
   y=w*(D.knees[k+1]+A*D.natural[k+1]+B*D.long[k+1]+H*D.gated[k+1]);
   z=w*(D.knees[k+2]+A*D.natural[k+2]+B*D.long[k+2]+H*D.gated[k+2]);
   if(S||M||P){
    x+=w*(S*D.stiff[k]+M*D.firm[k]+P*D.compress[k]);
    y+=w*(S*D.stiff[k+1]+M*D.firm[k+1]+P*D.compress[k+1]);
    z+=w*(S*D.stiff[k+2]+M*D.firm[k+2]+P*D.compress[k+2])
   }
  }
  const d=x*x+y*y+z*z;
  const a=c.cap&&D.mask[i]?1+D.mask[i]*(1/Math.sqrt(1+d/(c.limit*c.limit))-1):1;
  peak=Math.max(peak,d*a*a);
  if(out){
   const id=D.live[i],v=3*id;
   out[v]+=x*a;out[v+1]+=y*a;out[v+2]+=z*a;
   if(out===skin)heat[id]=Math.sqrt(d)*a;
  }
 }
 return Math.sqrt(peak);
}
function positions(t,c,out,baseOnly=false){
 const k=D.poses[t]*N*3;
 for(let i=0;i<N*3;i++)out[i]=.05*(D.pose[k+i]+(c.knee?0:D.oldPose[k+i]));
 if(out===skin||out===ref){
  const q=D.poses[t]*C*3;
  for(let i=0;i<C*3;i++)(out===skin?core:refCore)[i]=.05*(D.inner[q+i]+(c.knee?0:D.oldInner[q+i]));
 }
 if(!baseOnly)residual(t,c,c===cfg?factor:scales(c),out);
}
function status(c){
 if(source.wardrobe&&!D.natural)return wardrobe.status(c);
 if(source.material)return materialStatus(c);
 const base=c.amp.every(a=>a===1),known=presets.slice(0,4).some(p=>p.gain===c.gain&&p.tail===c.tail&&p.knee===c.knee);
 if(c.amp.every(a=>a===0))return ['Скелетная поза','Динамические отклонения отключены.',false];
 if(!known)return ['Предпросмотр','Смешение траекторий. Требуется проверка в Vellum.',true];
 if(!base||c.limit!==6||!c.cap||c.gain!==9||c.tail!==.06||!c.knee)return ['Расчёт + обработка','Основа Vellum. Пересечения после изменений не проверены.',true];
 return ['Проверенный кеш','Vellum · SF7. Поправки суставов включены.',false]
}
let curvePending=false,curveTimer;
function recalc(dragging){
 clearTimeout(curveTimer);
 factor=scales(cfg);
 if(!dragging)eligible();
 curvePending=dragging;
 function sample(){
  curve=new Float32Array(F);
  for(let t=0;t<F;t++)curve[t]=residual(t,cfg,factor,null,selected);
  curvePending=false
 }
 if(dragging)curveTimer=setTimeout(()=>{sample();chart()},140);
 else sample();
 const [text,hint,approx]=status(cfg);
 $('mode').className=approx?'amber':'green';$('mode').textContent=text;$('hint').textContent=hint;
 const match=presets.findIndex(p=>JSON.stringify(p)===JSON.stringify(cfg));
 $('preset').selectedIndex=match<0?presets.length:match;
}
function calculate(){
 positions(f,cfg,skin);
 const choice=$('ref').selectedIndex;
 const base=source.wardrobe&&!D.natural?wardrobe.measured:best;
 positions(f,[cfg,presets[1],base,snap??base][choice],ref,choice===0);
 const i=((zone*2+side)*F+f)*12;
 const vec=n=>Array.from(D.frames.subarray(i+n*3,i+n*3+3));
 const [h,v,n]=[[1,2,3],[2,3,1],[1,3,2]][cut];
 const normal=vec(n),origin=vec(0).map((x,i)=>x+normal[i]*Number($('offset').value));
 plane={origin,normal,h:vec(h),v:vec(v)};
}

// Evaluate the same exterior on the active and reference poses. The core stays on Reserve.
const fineSkin=new Float32Array(source.material?0:source.nh*3),fineRef=new Float32Array(source.nh*3),fineHeat=new Float32Array(source.nh);
let outer,baselineSkin,outerTri,outerHeat;
function updateExterior(){
 if(source.material){
  outer=skin;baselineSkin=ref;outerTri=$('dense').checked?D.highTri:D.tri;outerHeat=heat;
  materialMetrics();return
 }
 if(!$('dense').checked){
  outer=skin;baselineSkin=ref;outerTri=D.tri;outerHeat=heat;return
 }
 outer=fineSkin;baselineSkin=fineRef;outerTri=D.highTri;outerHeat=fineHeat;
 const {start,control,blend}=D;
 for(let i=0;i<source.nh;i++){
  let x=0,y=0,z=0,u=0,v=0,w=0,a=0;
  for(let j=start[i];j<start[i+1];j++){
   const t=blend[j],id=control[j],k=3*id;
   x+=skin[k]*t;y+=skin[k+1]*t;z+=skin[k+2]*t;
   u+=ref[k]*t;v+=ref[k+1]*t;w+=ref[k+2]*t;
   a+=heat[id]*t
  }
  const k=i*3;
  outer[k]=x;outer[k+1]=y;outer[k+2]=z;
  baselineSkin[k]=u;baselineSkin[k+1]=v;baselineSkin[k+2]=w;
  outerHeat[i]=a
 }
}
