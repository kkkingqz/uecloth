// Immutable Vellum clips and the original material lab share the Studio canvases.
const wardrobe=(()=>{
 const measured={gain:11,tail:.031,knee:true,cap:false,limit:6,amp:Array(9).fill(1),stretch:110,mobility:91,volume:75};
 const bodies={
  S:[155,'98 / 84,1 / 107,6'],B:[160,'79,7 / 67,5 / 91,1'],T:[184,'98 / 71,5 / 101,3']
 };
 const products={free:'Без одежды',tee:'Tee-A01 · единый размер',skirt:'Юбка · пояс 80 см'};
 const ranges={
  tee:[['Вся серия',0,270],['Усадка',0,75],['Подъём рук',75,129],['Удержание',129,171],['Опускание рук',171,225],['Затухание',225,270]],
  skirt:[['Вся серия',0,436],['Усадка',0,120],['Три приседа',120,260],['Развороты',261,365],['Затухание',366,436]],
  free:[['Вся серия',0,317],['Усадка',0,39],['Подъём и опускание рук',39,163],['Быстрый присед',164,217],['Разворот',218,247],['Затухание',248,317]]
 };
 let body,item,record,loading=false,cloth,faceStrain,frameOfCloth=-1,maxStretch=0,labState;
 const lab=(b,g)=>g==='free'&&b==='S';
 const series=(b,g)=>lab(b,g)?ranges.skirt.map((clip,i)=>i===3?['Развороты и остановка',261,436]:clip):ranges[g];
 const raw=c=>!c.cap&&c.amp.every(v=>v===1);
 const status=c=>raw(c)?
  ['Vellum · запись','Без коррекции движения после расчёта.',false]:
  ['Предпросмотр',D.cloth?'Смещения кожи изменены. Ткань и счётчики остались из исходного расчёта.':'Изменения применены к записанному движению после расчёта.',true];
 const types={clothOrigin:Float32Array,overUV:Uint8Array,highTri:Uint32Array,live:Uint32Array,edges:Uint32Array,frames:Float32Array,
  weights:Float32Array,mask:Float32Array,tri:Uint16Array,innerTri:Uint16Array,poses:Uint16Array,
  tail:Uint16Array,clothTri:Uint16Array,clothRest:Float32Array};
 async function unpack(name,digest,steps){
  const b64=$('bin-'+digest).textContent;
  let compressed;
  if(Uint8Array.fromBase64)compressed=Uint8Array.fromBase64(b64);
  else{
   const binary=atob(b64),bytes=new Uint8Array(binary.length);
   for(let i=0;i<bytes.length;i++)bytes[i]=binary.charCodeAt(i);
   compressed=bytes;
  }
  const buf=await new Response(new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const Type=types[name]||Int16Array,a=new Type(buf);
  if(Type===Int16Array&&!['oldPose','oldInner'].includes(name)){
   const stride=name==='pose'?N*3:name==='inner'?C*3:name==='cloth'?a.length/steps:26767*3;
   const low=new Uint8Array(buf).slice(0,a.length),high=new Uint8Array(buf,a.length);
   // Unshuffle planes before accumulating. Writes overlap the upper plane only behind the read cursor.
   for(let i=0;i<a.length;i++)a[i]=low[i]|(high[i]<<8);
   for(let i=stride;i<a.length;i++)a[i]+=a[i-stride];
  }
  return a
 }
 function vertices(){
  if(frameOfCloth===f)return cloth;
  for(let i=0;i<cloth.length;i++)cloth[i]=D.cloth[f*cloth.length+i]*.05+(D.clothOrigin?.[3*f+i%3]??0);
  const tri=D.clothTri,rest=D.clothRest;
  const len2=(p,a,b)=>(p[a]-p[b])**2+(p[a+1]-p[b+1])**2+(p[a+2]-p[b+2])**2;
  maxStretch=0;
  for(let i=0;i<tri.length;i+=3){
   let ratio=1;
   for(let j=0;j<3;j++){
    const a=3*tri[i+j],b=3*tri[i+(j+1)%3];
    ratio=Math.max(ratio,len2(cloth,a,b)/len2(rest,a,b))
   }
   faceStrain[i/3]=Math.sqrt(ratio)-1;maxStretch=Math.max(maxStretch,faceStrain[i/3])
  }
  frameOfCloth=f;
  return cloth;
 }
 const show=(id,visible)=>$(id).hidden=!visible;
 function configure(){
  const isLab=lab(body,item),clothed=!!D.cloth;
  document.querySelector('.brand').innerHTML='<b>TRP</b>　 /　 SF7 STUDIO　 ·　 ANNY '+body+'　 ·　 60 ГЦ';
  for(const btn of $('figures').children)pressed(btn,btn.dataset.body===body);
  for(const btn of $('garments').children)pressed(btn,btn.dataset.item===item);
  $('product').textContent=isLab?'Без одежды · лаборатория параметров':products[item];
  $('measurements').textContent='Грудь / талия / бёдра　'+bodies[body][1]+' см';
  $('measurements').title='Обхваты фигуры без нагрузки';
  for(const id of ['preset','material','primary','kneeLabel'])show(id,isLab);
  $('regional').open=!isLab&&!clothed;
  show('fabricPanel',clothed);show('rewind',clothed);
  show('beltLabel',item==='skirt');show('rise',item==='skirt');
  show('uvLabel',item==='tee');show('uvCount',item==='tee');
  show('physical',!isLab);
  show('activity',clothed);
  $('ref').options[1].disabled=!isLab;
  $('ref').options[2].textContent=isLab?'Рекомендованные':'Исходная запись';
  $('ref').selectedIndex=0;
  $('ref').options[3].disabled=true;
  $('clip').replaceChildren();
  const seq=series(body,item);
  clips.splice(0,clips.length,...seq.map(([,a,b])=>[a,b]));
  for(const [title] of seq)$('clip').add(new Option(title));
  const inspectFrame=(id,txt,z,t)=>{
   $(id).textContent=txt+' · '+t;
   $(id).onclick=()=>{
    stop();$('clip').selectedIndex=0;f=t;side=z===8?1:0;
    $('ref').selectedIndex=isLab?1:0;split=true;
    $('skin').checked=$('core').checked=$('showRef').checked=true;
    camera={...startCamera,focus:true,yaw:z===9?1.35:.33};layer=0;choose(z)
   }
  };
  if(item==='tee'){
   inspectFrame('toKnee','Грудь',0,150);inspectFrame('toArm','Плечо',7,129)
  }else if(item==='skirt'){
   inspectFrame('toKnee','Пояс',1,120);inspectFrame('toArm','Присед',5,204)
  }else{
   inspectFrame('toKnee','Колено',9,isLab?138:181);inspectFrame('toArm','Запястье',8,isLab?276:236)
  }
  $('fitMeasure').textContent=item==='tee'?'Подъём рук':'Пояс в кадре';
  $('physical').textContent='Записано в Vellum · профиль 347. Величины ниже меняют показ кожи после расчёта.';
  $('fabricPanel').title=record.stats.pattern?'Выкройка и материал · '+record.stats.pattern.slice(0,12):'';
  syncHeat()
 }
 function syncHeat(){
  $('uvHeat').disabled=!$('showCloth').checked;
  $('clothHeat').disabled=!$('showCloth').checked;
  show('heatScale',$('clothHeat').checked&&$('showCloth').checked)
 }
 async function select(b,g,restore=null){
  if(loading)return;
  const next=source.catalog[b+'-'+g];
  if(!next){toast('Эта запись ещё не собрана');return}
  loading=true;stop();clearTimeout(curveTimer);
  const same=item===g&&F===next.steps;
  const oldClip=$('clip').selectedIndex;
  if(body&&lab(body,item))labState=copy(cfg);
  document.body.dataset.ready='0';$('cover').hidden=false;document.querySelector('main').inert=true;
  try{
   const blocks=Object.entries(next.blocks);
   for(const key of Object.keys(D))if(next.blocks[key]!==record?.blocks[key])delete D[key];
   for(const [i,[name,digest]] of blocks.entries()){
    if(D[name])continue;
    $('cover').textContent='Anny '+b+' · '+products[g]+'　'+(i+1)+' / '+blocks.length;
    D[name]=await unpack(name,digest,next.steps)
   }
   if(D.poses.length!==next.steps||D.knees.length!==next.steps*D.live.length*3||
      D.frames.length!==22*12*next.steps||!!D.cloth!==(g!=='free')||
      (D.cloth&&D.cloth.length!==next.steps*D.clothRest.length))throw Error('Неполная траектория');
   body=b;item=g;record=next;F=record.steps;
   cloth=D.cloth&&new Float32Array(D.clothRest.length);
   faceStrain=D.cloth&&new Float32Array(D.clothTri.length/3);
   frameOfCloth=-1;areaKey=null;baseVolumes.clear();heat.fill(0);snap=null;
   cfg=copy(lab(body,item)?labState||best:measured);
   configure();
   if(!same){
    f=item==='tee'?75:item==='skirt'?0:lab(body,item)?120:39;
    zone=item==='skirt'?1:0;cut=zone===0?1:0;side=0;layer=0;
    camera={...startCamera};center();split=false;
    $('showCloth').checked=true;syncHeat()
   }else $('clip').selectedIndex=oldClip;
   if(restore){
    cfg=restore.settings;
    const v=restore.view;
    if(v){
     ({f,zone,side,cut,layer}=v);$('clip').selectedIndex=v.clip;
     center();camera={...startCamera};split=false;
     $('offset').min=-950;$('offset').max=950;$('offset').value=v.offset;
     $('commonScale').checked=v.commonScale!==false;
     $('uvHeat').checked=!!v.uvHeat;
     $('showCloth').checked=v.showCloth!==false;$('clothHeat').checked=!!v.clothHeat;syncHeat()
    }
   }
   update();$('cover').hidden=true;document.body.dataset.ready='1';
   document.body.dataset.scene=body+'-'+item
  }catch(e){
   $('cover').textContent='Не удалось открыть запись. '+e.message;console.error(e)
  }finally{loading=false;document.querySelector('main').inert=false}
 }
 function readout(){
  const seq=series(body,item);
  $('phase').textContent=seq.slice(1).reverse().find(([,a,b])=>f>=a&&f<=b)?.[0]||seq[0][0];
  if(!D.cloth)return;
  vertices();
  const m=record.stats;
  $('amount').textContent=item==='tee'?num(m.angle[f],0)+'°':num(m.belt[f]/10,1)+' см';
  $('extension').textContent=num(100*maxStretch)+' %';
  $('skinHits').textContent=m.contact[f]+' пар';
  $('folds').textContent=m.cloth_self[f]+' пар';
  $('skinHits').className=m.contact[f]?'amber':'green';
  $('folds').className=m.cloth_self[f]?'amber':'green';
  if(m.rise){
   $('rise').textContent=(m.rise[f]>0?'+':'')+num(m.rise[f])+' мм';
   $('rise').className=m.rise[f]<-300?'amber':'';
  }
  if(D.overUV){
   $('uvCount').textContent=m.overUV[f]+' / '+(D.clothTri.length/3);
   $('uvCount').className=m.overUV[f]?'amber':'green'
  }
  $('contactNote').className=m.rise?.[f]<-300?'amber':'';
  $('contactNote').textContent=m.rise?.[f]<-300?'Пояс сместился вниз. Нажмите «К началу», чтобы посмотреть усадку.':!raw(cfg)?'Показаны пересечения исходной записи.':'Грани в исходном расчёте · кадр '+f;
  $('activity').textContent=layer===1?'Ткань на срезе':!$('showCloth').checked?'Ткань скрыта':$('clothHeat').checked?'Удлинение ткани':'Ткань'
 }
 function restoreState(o){
  const legacy=['TRP-SF7-1','TRP-SF7-2'].includes(o.format);
  if(legacy?o.body!=='Anny S':o.format!=='TRP-SF7-3')throw Error();
  const b=o.body?.match(/^Anny ([SBT])$/)?.[1],g=legacy?'free':o.garment;
  if(!b||!['tee','skirt','free'].includes(g))throw Error();
  const data=source.catalog[b+'-'+g],v=o.view,settings=validate(o),seq=series(b,g);
  if(!data||(!legacy&&o.pattern!==(data.stats.pattern||null)))throw Error();
  if(!lab(b,g)&&['knee','gain','tail','stretch','volume','mobility'].some(k=>settings[k]!==measured[k]))throw Error();
  if(v){
   for(const [k,max] of Object.entries({f:data.steps-1,zone:10,side:1,cut:2,layer:2,clip:seq.length-1})){
    if(!Number.isInteger(v[k])||v[k]<0||v[k]>max)throw Error()
   }
   if(!Number.isInteger(v.offset)||Math.abs(v.offset)>(v.zone===10?950:220))throw Error();
   if(v.f<seq[v.clip][1]||v.f>seq[v.clip][2])throw Error()
  }
  return select(b,g,{view:v,settings})
 }
 function state(){
  const native=lab(body,item);
  return {format:native?'TRP-SF7-2':'TRP-SF7-3',body:'Anny '+body,
   ...(native?{}:{garment:item,pattern:record.stats.pattern||null}),...cfg,
   view:{f,zone,side,cut,layer,offset:Number($('offset').value),clip:$('clip').selectedIndex,
    ...(native?{}:{showCloth:$('showCloth').checked,clothHeat:$('clothHeat').checked,uvHeat:$('uvHeat').checked,commonScale:$('commonScale').checked})}}
 }
 function filesUI(){
  $('save').onclick=()=>{
   const a=document.createElement('a');
   a.href=URL.createObjectURL(new Blob([JSON.stringify(state(),null,2)],{type:'application/json'}));
   a.download='SF7_Anny_'+body+'_'+(lab(body,item)?'':item+'_')+f+'.json';
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)
  };
  $('load').onclick=()=>$('file').click();
  $('file').onchange=async e=>{
   const file=e.target.files[0];if(!file)return;
   try{
    if(file.size>65536)throw Error();
    await restoreState(JSON.parse(await file.text()));toast('Настройки загружены')
   }catch{toast('Нужен корректный JSON для одной из записей SF7 Studio')}
   finally{$('file').value=''}
  }
 }
 function init(){
  // Camera controls must not cover a dropped skirt or raised wrists.
  const angles=$('bodyStage').querySelector('.tabs');
  angles.id='angles';$('bodyStage').after(angles);angles.append($('focus'));
  const scale=document.createElement('label');
  scale.className='check';
  scale.innerHTML='<input id="commonScale" type="checkbox" checked>Общий масштаб';
  scale.title='Единый масштаб и линия стоп для трёх фигур в пределах одного опыта. Снимите флажок для подгонки камеры по росту.';
  $('plane').parentElement.after(scale);$('commonScale').onchange=()=>{camera={...startCamera};paint()};
  const rewind=document.createElement('button');
  rewind.id='rewind';rewind.className='slim';rewind.textContent='К началу';
  rewind.title='Показать начальное раскрытие вещи до усадки под действием тяжести';
  rewind.onclick=()=>{stop();$('clip').selectedIndex=0;f=0;update()};
  $('toKnee').before(rewind);
  $('knee').parentElement.id='kneeLabel';
  const panel=document.createElement('div');
  panel.id='fabricPanel';
  panel.innerHTML=`
   <div class="row"><label class="check" id="clothKey"><input id="showCloth" type="checkbox" checked><span id="activity">Ткань</span></label>
   <label class="check" title="Максимальное удлинение ребра каждой грани к её размеру в покое"><input id="clothHeat" type="checkbox">Удлинение</label></div>
   <div id="heatScale"><div id="strainKey"></div><div class="row"><small>≤ 0%</small><small>≥ 25%</small></div></div>
   <div id="fabricFacts">
    <span id="fitMeasure"></span><output id="amount"></output>
    <span title="Наибольшее геометрическое удлинение одного ребра за кадр, без учёта направления нитей">Пик удлинения</span><output id="extension"></output>
    <label class="check" id="uvLabel" title="Красные грани выходят за контрольные пределы 30% или 20% по осям выкройки. Включить подсветку в 3D."><input id="uvHeat" type="checkbox">За пределом UV</label><output id="uvCount"></output>
    <span title="Изменение средней высоты пояса относительно таза с кадра 0" id="beltLabel">Сдвиг пояса</span><output id="rise"></output>
    <span>Ткань и кожа</span><output id="skinHits"></output>
    <span>Ткань с собой</span><output id="folds"></output>
   </div><small id="contactNote"></small>`;
  $('material').before(panel);
  const info=document.createElement('div');info.id='physical';info.className='rule';panel.after(info);
  for(const b of $('figures').children)b.onclick=()=>{if(b.dataset.body!==body)select(b.dataset.body,item)};
  for(const b of $('garments').children)b.onclick=()=>{if(b.dataset.item!==item)select(body,b.dataset.item)};
  for(const id of ['showCloth','clothHeat','uvHeat'])$(id).onchange=()=>{
   if(id!=='showCloth'&&$(id).checked)$(id==='uvHeat'?'clothHeat':'uvHeat').checked=false;
   syncHeat();paint()
  };
  $('reset').textContent='Сбросить';
  $('reset').onclick=()=>{
   cfg=copy(lab(body,item)?best:measured);$('ref').selectedIndex=0;split=false;
   $('showCloth').checked=$('skin').checked=$('showRef').checked=true;
   $('uvHeat').checked=$('clothHeat').checked=false;syncHeat();update()
  };
  filesUI();
  return select('S','tee')
 }
 return {init,status,measured,vertices,readout,state,restoreState,
  get cameraZ(){
   const origin=$('commonScale').checked?({S:102,B:102,T:79})[body]:({S:-43,B:-18,T:79})[body];
   return item==='skirt'?-35:origin+(item==='tee'?57:-38)
  },
  get cameraSize(){
   const size=$('commonScale').checked?184:bodies[body][0];
   return item==='skirt'?Math.max(2140,size*10+390):size*10+(item==='tee'?510:330)
  },
  get violations(){return D.overUV&&$('uvHeat').checked},
  get strain(){return $('clothHeat').checked?faceStrain:null}
 }
})();
