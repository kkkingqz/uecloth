const mint='#65e7c5',amber='#ffbf79',blue='#88acfa';
let camera={yaw:.33,tilt:.07,zoom:1,x:0,y:0,focus:false},pan={x:0,y:0,zoom:1};
const scratch=new Float32Array(3*source.nh);
function canvas(id){
 const el=$(id),w=el.clientWidth,h=el.clientHeight,d=Math.min(2,devicePixelRatio);
 if(el.width!==Math.round(w*d)||el.height!==Math.round(h*d)){el.width=Math.round(w*d);el.height=Math.round(h*d)}
 const ctx=el.getContext('2d');ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,w,h);
 ctx.font='12px system-ui';ctx.lineJoin='round';return [ctx,w,h]
}
function path(c,pts,color,width=1,fill=null){
 c.beginPath();for(const [x,y] of pts)c.lineTo(x,y);
 if(fill){c.closePath();c.fillStyle=fill;c.fill()}
 c.lineWidth=width;c.strokeStyle=color;c.stroke()
}
function cutsOf(vertices,tri){
 const {h,v,normal:n,origin:o}=plane;
 for(let i=0;i<vertices.length;i+=3){
  const x=vertices[i]-o[0],y=vertices[i+1]-o[1],z=vertices[i+2]-o[2];
  scratch[i]=x*n[0]+y*n[1]+z*n[2];scratch[i+1]=x*h[0]+y*h[1]+z*h[2];scratch[i+2]=x*v[0]+y*v[1]+z*v[2];
 }
 const pts=[];
 function edge(a,b){
  const k=scratch[a]/(scratch[a]-scratch[b]);
  pts.push(scratch[a+1]+(scratch[b+1]-scratch[a+1])*k,scratch[a+2]+(scratch[b+2]-scratch[a+2])*k);
 }
 for(let i=0;i<tri.length;i+=3){
  const a=tri[i]*3,b=tri[i+1]*3,c=tri[i+2]*3,u=scratch[a]>0,w=scratch[b]>0,r=scratch[c]>0;
  if(u===w&&w===r)continue;
  if(u!==w)edge(a,b);if(w!==r)edge(b,c);if(r!==u)edge(c,a)
 }
 return pts
}
function drawSection(){
 const [c,w,h]=canvas('section'),count=split?2:1,W=w/count;
 const bounds=[440,420,460,420,470,300,240,230,150,300,cut===0?1150:1850];
 const s=Math.min(W,h)*pan.zoom/bounds[zone],step=[1,2,5,10,20,25,50,100,200,500,1000,2000].find(v=>v*s>=19)??5000;
 const garment=D.cloth&&$('showCloth').checked?cutsOf(wardrobe.vertices(),D.clothTri):null;
 const actual=cutsOf(outer,outerTri),baseline=cutsOf(baselineSkin,outerTri),inner=cutsOf(core,D.innerTri);
 for(let j=0;j<count;j++){
  const cx=W/2+pan.x,cy=h/2+pan.y;
  c.save();c.translate(j*W,0);c.beginPath();c.rect(0,0,W,h);c.clip();
  for(let x=cx%(step*s);x<W;x+=step*s)path(c,[[x,0],[x,h]],'#1a2a38');
  for(let y=cy%(step*s);y<h;y+=step*s)path(c,[[0,y],[W,y]],'#1a2a38');
  path(c,[[cx,0],[cx,h]],'#31445a');path(c,[[0,cy],[W,cy]],'#31445a');
  let visible=0;
  function draw(pts,color,width){
   c.beginPath();c.lineCap='round';c.lineWidth=width;c.strokeStyle=color;
   for(let i=0;i<pts.length;i+=4){
    const x=cx+s*pts[i],y=cy-s*pts[i+1];
    if(x>=0&&x<=W&&y>=0&&y<=h)visible++;
    c.moveTo(x,y);c.lineTo(cx+s*pts[i+2],cy-s*pts[i+3])
   }
   c.stroke()
  }
  if($('core').checked)draw(split&&!j?cutsOf(refCore,D.innerTri):inner,blue,1.7);
  if((split&&!j)||(!split&&$('showRef').checked))draw(baseline,amber,1.8);
  if((!split||j)&&$('skin').checked)draw(actual,mint,2.15);
  if(garment&&(!split||j))draw(garment,'#fa8abd',2.6);
  c.textAlign='center';
  if(split){
   c.fillStyle=j?mint:amber;c.fillText(j?'Текущая':$('ref').selectedOptions[0].textContent,W/2,h-12);
   if(j)path(c,[[0,0],[0,h]],'#597595',2)
  }
  if(!visible){c.fillStyle='#d9e7f5';c.fillText('Срез вне области',W/2,h/2)}
  c.restore()
 }
 $('scale').textContent='Сетка '+step+' мм';
 return actual;
}
// Depth-buffered orthographic scan. The standalone viewer also runs with WebGL disabled.
const raster=document.createElement('canvas'),rc=raster.getContext('2d'),projected=new Float32Array(3*source.nh);
let pic,depth;
function surface(c,w,h,p,tri,project,cloth=false){
 const d=Math.min(1.5,Math.max(1,devicePixelRatio)),W=Math.round(w*d),H=Math.round(h*d);
 if(!pic||W!==raster.width||H!==raster.height){
  raster.width=W;raster.height=H;pic=rc.createImageData(W,H);depth=new Float32Array(W*H)
 }
 const data=pic.data;
 if(!cloth){depth.fill(-Infinity);data.fill(0)}
 const V=projected;
 const violations=cloth&&wardrobe.violations;
 const strain=cloth&&wardrobe.strain;
 for(let i=0;i<p.length;i+=3){
  const q=project(p[i],p[i+1],p[i+2]);V[i]=q[0]*d;V[i+1]=q[1]*d;V[i+2]=q[2]*d
 }
 for(let i=0;i<tri.length;i+=3){
  const a=3*tri[i],b=3*tri[i+1],k=3*tri[i+2],x=V[a],y=V[a+1],z=V[a+2];
  const u=V[b]-x,v=V[b+1]-y,t=V[b+2]-z,r=V[k]-x,s=V[k+1]-y,q=V[k+2]-z;
  const area=u*s-v*r;if(Math.abs(area)<.001)continue;
  const x0=Math.max(0,Math.ceil(x+Math.min(0,u,r))),x1=Math.min(W-1,Math.floor(x+Math.max(0,u,r)));
  const y0=Math.max(0,Math.ceil(y+Math.min(0,v,s))),y1=Math.min(H-1,Math.floor(y+Math.max(0,v,s)));
  if(x1<x0||y1<y0)continue;
  const nx=(v*q-t*s)/area,ny=(t*r-u*q)/area;
  const dot=(-.38*nx-.57*ny+.72)/Math.sqrt(1+nx*nx+ny*ny);
  const light=.32+.64*Math.max(0,dot)+.04*Math.min(1,(nx*nx+ny*ny)/12);
  let R=151,G=195,B=210;
  if(cloth){
   R=247;G=121;B=171;
   if(violations){
    const bad=D.overUV[(f*tri.length+i)/3];
    R=bad?255:113;G=bad?61:168;B=bad?55:194;
   }else if(strain){
    const hot=clamp(strain[i/3]*4,0,1);
    R=66+189*hot;G=205-131*hot;B=202-122*hot;
   }
  }else if(layer===1){R=135;G=157;B=243}
  else if(layer===2){
   const amount=Math.min(2,(outerHeat[tri[i]]+outerHeat[tri[i+1]]+outerHeat[tri[i+2]])/60);
   R=amount<1?72:72+184*(amount-1);G=amount<1?119+129*amount:248-127*(amount-1);B=amount<1?210:210-146*(amount-1)
  }
  R*=light;G*=light;B*=light;
  const ia=1/area,dx=s*ia,dy=-v*ia;
  for(let j=y0;j<=y1;j++){
   let m=((x0-x)*s-(j-y)*r)*ia,n=(u*(j-y)-v*(x0-x))*ia,idx=j*W+x0;
   for(let l=x0;l<=x1;l++,idx++,m+=dx,n+=dy){
    if(m<0||n<0||m+n>1)continue;
    const Z=z+t*m+q*n;
    if(Z<=depth[idx])continue;
    depth[idx]=Z;const o=idx*4;data[o]=R;data[o+1]=G;data[o+2]=B;data[o+3]=255
   }
  }
 }
 if(!cloth&&D.cloth&&$('showCloth').checked&&layer!==1){
  surface(c,w,h,wardrobe.vertices(),D.clothTri,project,true);return
 }
 rc.putImageData(pic,0,0);c.drawImage(raster,0,0,w,h)
}
function drawBody(section){
 const [c,w,h]=canvas('body');
 const a=camera.yaw,b=camera.tilt,ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b);
 let mx=0,my=0,mz=-43;
 if(camera.focus)[mx,my,mz]=plane.origin;
 else{
  const ix=((20)*F+f)*12;
  my=D.frames[ix+1]-75*D.frames[ix+4]+10*D.frames[ix+7];mx=D.frames[ix]-75*D.frames[ix+3]+10*D.frames[ix+6];
 }
 if(source.wardrobe&&!camera.focus)mz=wardrobe.cameraZ;
 const size=source.wardrobe&&!camera.focus?wardrobe.cameraSize:camera.focus?[640,630,650,550,700,660,620,520,330,580,1770][zone]:1820;
 const s=Math.min(w*1.42,h)/size*camera.zoom;
 function project(X,Y,Z){
  const x=X-mx,y=Y-my,z=Z-mz,u=ca*x+sa*y,v=sa*x-ca*y;
  return [w/2+camera.x+s*u,h/2+camera.y+s*(sb*v-cb*z),s*(cb*v+sb*z)]
 }
 for(let i=0;i<w;i+=28)path(c,[[i,0],[i,h]],'#172632');
 for(let i=0;i<h;i+=28)path(c,[[0,i],[w,i]],'#172632');
 surface(c,w,h,layer===1?core:outer,layer===1?D.innerTri:outerTri,project);
 if($('plane').checked){
  function point(u,v){return project(...plane.origin.map((t,i)=>t+u*plane.h[i]+v*plane.v[i]))}
  const r=zone===10?800:zone===8?80:zone===9?145:195;
  path(c,[point(-r,-r),point(-r,r),point(r,r),point(r,-r)],'#59e8c290',1,'#5ef0cb1b');
  c.beginPath();
  for(let i=0;i<section.length;i+=4){
   c.moveTo(...point(section[i],section[i+1]));c.lineTo(...point(section[i+2],section[i+3]))
  }
  c.lineWidth=1.6;c.strokeStyle=mint;c.stroke();
  const o=point(0,0);c.beginPath();c.arc(o[0],o[1],3,0,Math.PI*2);c.fillStyle='#ecfff9';c.fill()
 }
 $('orient').textContent=['Кожа','Ядро','0 → 40+ мм'][layer]+' · '+(layer===1?'8 500':outerTri===D.highTri?'137 100':'27 420')+' △'
}
