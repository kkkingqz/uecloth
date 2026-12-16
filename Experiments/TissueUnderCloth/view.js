// Positions in cm, the same orthographic camera for both measurements.
function decode(d) {
  function array(text, Type=Float32Array) {
    const raw=atob(text), data=new Uint8Array(raw.length)
    for(let i=0;i<raw.length;++i)data[i]=raw.charCodeAt(i)
    return new Type(data.buffer)
  }
  const body=array(d.body,Uint16Array)
  for(const mode of Object.values(d.options)){
    for(const k of ['x','z','tri','cloth','uv'])if(mode[k])mode[k]=array(mode[k],k==='tri'?Uint16Array:Float32Array)
  }
  function draw(img,key,f,view){
    const mode=d.options[key],garment=mode.cloth&&view.dress
    const M=d.size,N=garment?mode.n:0,n=M+N,w=img.width,h=img.height
    const x=new Float32Array(n*3),tri=new Uint16Array(body.length+(garment?mode.tri.length:0))
    x.set(mode.x.subarray(3*f*M,3*(f+1)*M));tri.set(body)
    if(garment){
      x.set(mode.cloth.subarray(3*f*N,3*(f+1)*N),3*M)
      for(let i=0;i<mode.tri.length;i++)tri[body.length+i]=mode.tri[i]+M
    }
    const light=new Float32Array(x.length),screen=new Float32Array(x.length)
    const k=h/view.span
    const start=3*(f*M+d.marks[view.marker])
    const focus=view.marker<0?[d.options.free.x[3*f*M]-d.options.free.x[0],0,2]:d.options.free.x.subarray(start,start+3)
    const c=Math.cos(view.yaw),s=Math.sin(view.yaw),a=Math.cos(view.pitch),b=Math.sin(view.pitch)
  function normals(x,n) {
    n.fill(0)
    for(let i=0;i<tri.length;i+=3) {
      const a=3*tri[i],b=3*tri[i+1],c=3*tri[i+2]
      const u=x[b]-x[a],v=x[b+1]-x[a+1],w=x[b+2]-x[a+2]
      const p=x[c]-x[a],q=x[c+1]-x[a+1],r=x[c+2]-x[a+2]
      const X=v*r-w*q,Y=w*p-u*r,Z=u*q-v*p
      for(let j=i;j<i+3;j++) {
        const t=3*tri[j]
        n[t]+=X;n[t+1]+=Y;n[t+2]+=Z
      }
    }
    for(let i=0;i<n.length;i+=3) {
      const s=1/(Math.sqrt(n[i]**2+n[i+1]**2+n[i+2]**2)||1)
      n[i]*=s;n[i+1]*=s;n[i+2]*=s
    }
  }
    const rgb=img.data
    const depth=new Float32Array(w*h).fill(-Infinity)
    new Uint32Array(rgb.buffer).fill(0xfff7f3ed)
    normals(x,light)
    for(let i=0;i<x.length;i+=3) {
      const X=x[i]-focus[0],Y=x[i+1]-focus[1],Z=x[i+2]-focus[2]
      const t=s*X-c*Y
      screen[i]=(c*X+s*Y+view.panX)*k+w*.5
      screen[i+1]=h*.5-(a*Z-b*t+view.panY)*k
      screen[i+2]=b*Z+a*t
      const front=s*light[i]-c*light[i+1],right=c*light[i]+s*light[i+1]
      const up=a*light[i+2]-b*front,toward=b*light[i+2]+a*front
      const lum=.57+.48*Math.max(0,-.4*right+.6*up+.68*toward)+.11*(1-Math.abs(toward))
      const garmentPoint=i>=3*M
      const z=mode.z&&!garmentPoint?mode.z[f*M+i/3]:0
      const base=garmentPoint?[232,164,69]:[86,125,160]
      const color=z>0?[249,61,64]:[58,247,179]
      const t0=view.map?Math.min(1,Math.abs(z)*(z>0?2:6)):0
      for(let l=0;l<3;l++)light[i+l]=lum*((1-t0)*base[l]+t0*color[l])
    }
    for(let f=0;f<tri.length;f+=3) {
      const i=3*tri[f],j=3*tri[f+1],l=3*tri[f+2]
      const X=screen[i],Y=screen[i+1],Z=screen[i+2]
      const x0=Math.max(0,Math.floor(Math.min(X,screen[j],screen[l])))
      const x1=Math.min(w,Math.ceil(Math.max(X,screen[j],screen[l])))
      const y0=Math.max(0,Math.floor(Math.min(Y,screen[j+1],screen[l+1])))
      const y1=Math.min(h,Math.ceil(Math.max(Y,screen[j+1],screen[l+1])))
      if(x0>=x1||y0>=y1)continue
      const u=screen[j]-X,v=screen[j+1]-Y,p=screen[l]-X,q=screen[l+1]-Y
      const det=u*q-v*p
      if(Math.abs(det)<1e-8)continue
      for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++) {
        const dx=x+.5-X,dy=y+.5-Y
        const r=(dx*q-dy*p)/det,t=(dy*u-dx*v)/det,g=1-r-t
        if(Math.min(r,t,g)<0)continue
        const z=g*Z+r*screen[j+2]+t*screen[l+2],pix=y*w+x
        if(depth[pix]>=z)continue
        depth[pix]=z
        let pattern=1
        if(f>=body.length&&view.grid){
          const uv=mode.uv,o=(f-body.length)*2
          const u=g*uv[o]+r*uv[o+2]+t*uv[o+4],v=g*uv[o+1]+r*uv[o+3]+t*uv[o+5]
          const gap=Math.min(Math.abs(u-3*Math.round(u/3)),Math.abs(v-3*Math.round(v/3)))
          pattern=1-.52*Math.max(0,Math.min(1,(.07+.65/k-gap)*k))
        }
        for(let m=0;m<3;m++)rgb[4*pix+m]=pattern*(g*light[i+m]+r*light[j+m]+t*light[l+m])
      }
    }
    return mode.hits?mode.hits[f]:null
  }
  return {draw,frames:d.frames}
}
