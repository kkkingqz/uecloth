// All poses and modes come from the saved 60 Hz recording. Distances in cm.
function unpackFigure(d) {
  function array(text, Type=Float32Array) {
    const raw=atob(text), data=new Uint8Array(raw.length)
    for(let i=0;i<raw.length;++i) data[i]=raw.charCodeAt(i)
    return new Type(data.buffer)
  }
  const rest=array(d.rest,Float64Array), bones=array(d.bones,Uint8Array), weights=array(d.weights)
  const tri=array(d.tri,Uint16Array), matrices=array(d.matrix,Float64Array)
  const support=array(d.support), original=array(d.original), active=array(d.active,Uint16Array)
  const signals={}
  for(const name of Object.keys(d.signals)) signals[name]=array(d.signals[name],Float64Array)
  const vertices=()=>new Float32Array(rest.length)
  const base=vertices(), norm=vertices(), deformed=vertices(), light=vertices(), screen=vertices()
  const index=new Int32Array(rest.length/3).fill(-1)
  const pigment=new Int16Array(rest.length)
  const colors=[[37,180,180],[37,180,180],[140,129,218],[232,155,63],[232,155,63],[81,158,218],[81,158,218]]
  for(let i=0;i<active.length;++i) {
    index[active[i]]=i
    let zone=0
    for(let j=1;j<7;j++) if(original[i*7+j]>original[i*7+zone])zone=j
    const factor=Math.sqrt(original[i*7+zone])
    for(let c=0;c<3;c++) pigment[3*active[i]+c]=factor*(colors[zone][c]-[83,111,135][c])+128
  }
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
  let frame=-1
  function pose(f) {
    if(frame===f)return
    frame=f
    const m=matrices
    for(let i=0;i<rest.length;i+=3) {
      const x=rest[i],y=rest[i+1],z=rest[i+2]
      let X=0,Y=0,Z=0
      for(let j=3*i;j<3*i+9;j++) {
        const t=weights[j]
        if(!t)continue
        const k=(f*d.nb+bones[j])*12
        X+=t*(m[k]*x+m[k+1]*y+m[k+2]*z+m[k+3])
        Y+=t*(m[k+4]*x+m[k+5]*y+m[k+6]*z+m[k+7])
        Z+=t*(m[k+8]*x+m[k+9]*y+m[k+10]*z+m[k+11])
      }
      base[i]=X;base[i+1]=Y;base[i+2]=Z
    }
    normals(base,norm)
  }
  function shape(mode,gain=1) {
    if(mode==='pose') return base
    const mask=mode==='original'?original:support
    const q=signals[mode==='normal'||mode==='original'?'full':mode]
    deformed.set(base)
    for(let j=0;j<active.length;j++) {
      let x=0,y=0,z=0
      for(let part=0;part<7;part++) {
        const a=mask[7*j+part], i=frame*21+3*part
        x+=a*q[i];y+=a*q[i+1];z+=a*q[i+2]
      }
      const k=3*active[j]
      if(mode==='normal') {
        const l=norm[k]*x+norm[k+1]*y+norm[k+2]*z
        x=norm[k]*l;y=norm[k+1]*l;z=norm[k+2]*l
      }
      deformed[k]+=x*gain;deformed[k+1]+=y*gain;deformed[k+2]+=z*gain
    }
    return deformed
  }
  function point(x,id) {return [x[3*id],x[3*id+1],x[3*id+2]]}
  function draw(img,mode,view) {
    const x=shape(mode,view.gain),w=img.width,h=img.height
    const c=Math.cos(view.yaw),s=Math.sin(view.yaw),a=Math.cos(view.pitch),b=Math.sin(view.pitch)
    const k=h/view.span, focus=view.marker<0?[view.fixed?20:matrices[12*frame*d.nb+3],0,2]:point(base,d.marks[view.marker])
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
      for(let l=0;l<3;l++) light[i+l]=lum*([83,111,135][l]+(index[i/3]>=0?pigment[i+l]-128:0))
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
        for(let m=0;m<3;m++)rgb[4*pix+m]=g*light[i+m]+r*light[j+m]+t*light[l+m]
      }
    }
    const id=d.marks[view.zone],r=3*id
    return {x:screen[r],y:screen[r+1],mm:10*Math.hypot(x[r]-base[r],x[r+1]-base[r+1],x[r+2]-base[r+2])/view.gain,
            visible:screen[r+2]>=(depth[Math.floor(screen[r+1])*w+Math.floor(screen[r])]??Infinity)-.6}
  }
  return {pose,shape,draw,base,active,marks:d.marks}
}
