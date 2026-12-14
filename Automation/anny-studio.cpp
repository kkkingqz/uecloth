// CPU turntable for the Anny fit sheets. Positions in cm, orthographic camera.
#include <vector>
#include <cmath>
#include <algorithm>
using namespace std;
struct V {
    float x,y,z;
    V operator+(V v)const{return{x+v.x,y+v.y,z+v.z};}
    V operator-(V v)const{return{x-v.x,y-v.y,z-v.z};}
    V operator*(float k)const{return{x*k,y*k,z*k};}
    float dot(V v)const{return x*v.x+y*v.y+z*v.z;}
    V cross(V v)const{return{y*v.z-z*v.y,z*v.x-x*v.z,x*v.y-y*v.x};}
    V unit()const{return *this*(1.f/sqrtf(max(1e-14f,dot(*this))));}
};
struct Vertex { V pos,rest; float arm; };
struct Face {int a,b,c,id;};
float sq(float a){return a*a;}
float sat(float a){return clamp(a,0.f,1.f);}
V blend(V a,V b,float r){return a+(b-a)*sat(r);}
struct Shape {V eye; float scale,waist,neck,ankle,shoulder;};
V material(V p, float arm, int id, const Shape& m){
    float x=abs(p.x), y=p.y,z=p.z;
    float dx=(x-m.eye.x)/m.scale,dy=(y-m.eye.y)/m.scale,dz=(z-m.eye.z)/m.scale;
    if(id==2){
        float d=sq(dx+.04f)+sq(dz-.03f);
        if(sq(dx+.18f)+sq(dz-.19f)<.014f)return{255,255,247};
        if(d<.074f)return{32,24,29};
        if(d<.31f)return{87,58,41};
        return{250,242,225};
    }
    if(id>=3){
        float phase=atan2f(p.x,y-m.eye.y-7.5f*m.scale)+.045f*dz;
        float light=1+.06f*cosf(phase*43)+.08f*sinf(phase*18);
        return V{72,44,40}*light;
    }
    V skin={229,173,139};
    if(dz>-12 && dy<0){
        // Facial accents are evaluated in the local face frame.
        float lip=dz+6.56f-.10f*sq(x/m.scale);
        skin=blend(skin,{172,76,74},1.3f-sq(lip/.73f)-sq(x/(2.18f*m.scale)));
        float brow=dz-(1.79f+.09f*dx-.108f*dx*dx);
        skin=blend(skin,{76,43,38},2.1f-sq(brow/.21f)-sq((dx-.14f)/1.64f));
        float lash=dz-.54f-.05f*dx+.22f*dx*dx;
        skin=blend(skin,{80,46,43},1.32f-sq(lash/.17f)-sq(dx/1.54f));
        skin=blend(skin,{223,119,107},.31f*expf(-sq((dz+2.2f)/1.5f)-sq((dx-1.2f)/2.f)));
    }
    if(z<m.ankle+3 || z>m.neck+1 || arm>.62f)return skin;
    const V trim={144,232,212}, top={27,144,146}, pants={49,67,100};
    if(z<m.waist){
        float e=m.waist-z;
        if(e<.45f)return trim;
        if(e<4.f || z<m.ankle+5.5f)return{37,51,79};
        if(abs(e-4.1f)<.12f)return{80,109,129};
        return pants;
    }
    float collar=m.neck-3.4f-5.f*sat((-y-2)/8.f)+.055f*x*x-z;
    float strap=(m.shoulder*.80f+.42f*max(0.f,m.neck-6.f-z))-x;
    float limit=min({collar,strap,(.57f-arm)*10.f});
    if(limit<0)return skin;
    if(limit<.48f || z-m.waist<.6f)return trim;
    if(limit<1.15f)return{21,109,119};
    return top;
}

extern "C" void studio(const Vertex* v,int nv,const Face* faces,int nf,const Shape* shape,
                       float theta, float px,float cx,float ground, int w,int h,unsigned char* rgb){
    vector<V> p(nv),n(nv);
    vector<float> depth(w*h,-1.e8f);
    float co=cosf(theta),si=sinf(theta);
    for(int i=0;i<nv;i++){
        auto a=v[i].pos;
        p[i]={cx+px*(co*a.x+si*a.y),ground-px*a.z,px*(si*a.x-co*a.y)};
    }
    for(int i=0;i<nf;i++){
        auto [a,b,c,id]=faces[i];
        V u=(p[b]-p[a]).cross(p[c]-p[a]).unit();
        for(int j:{a,b,c})n[j]=n[j]+u;
    }
    for(auto& q:n) q=q.unit();
    auto set=[&](int k,V color){
        for(float x:{color.x,color.y,color.z})rgb[k++]=(unsigned char)clamp(x,0.f,255.f);
    };
    for(int j=0;j<h;j++) for(int i=0;i<w;i++){
        float shadow=.14f*expf(-sq((i-cx)/(30*px))-sq((j-ground)/(2*px)));
        for(float side:{-1.f,1.f})shadow+=.22f*expf(-sq((i-cx-(side*17*co-7*si)*px)/((7+6*abs(si))*px))-sq((j-ground+px*.3f)/(1.25f*px)));
        set((j*w+i)*3,V{237,242,244}*(1-shadow));
    }
    for(int i=0;i<nf;i++){
        auto [a,b,c,id]=faces[i];
        V A=p[a],B=p[b],C=p[c],u=B-A,t=C-A;
        float det=u.x*t.y-u.y*t.x;
        if(abs(det)<1.e-8f)continue;
        int x0=max(0,int(min({A.x,B.x,C.x}))),x1=min(w-1,int(max({A.x,B.x,C.x})));
        int y0=max(0,int(min({A.y,B.y,C.y}))),y1=min(h-1,int(max({A.y,B.y,C.y})));
        for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
            float dx=x+.5f-A.x,dy=y+.5f-A.y;
            float b1=(dx*t.y-dy*t.x)/det,b2=(u.x*dy-u.y*dx)/det,b0=1.f-b1-b2;
            if(min({b0,b1,b2})<-.00001f)continue;
            int k=y*w+x;
            float z=A.z+u.z*b1+t.z*b2;
            if(z<=depth[k])continue;
            depth[k]=z;
            V normal=(n[a]*b0+n[b]*b1+n[c]*b2).unit();
            if(normal.z<0)normal=normal*(-1.f);
            V rest=v[a].rest*b0+v[b].rest*b1+v[c].rest*b2;
            V color=material(rest,v[a].arm*b0+v[b].arm*b1+v[c].arm*b2,id,*shape);
            float key=sat(.35f+.65f*normal.dot({-.55f,-.60f,.58f}));
            float fill=sat(normal.dot({.88f,-.3f,.26f}));
            float spec=powf(sat(normal.dot({-.305f,-.335f,.891f})),22);
            float rim=powf(sat(normal.dot({.8f,-.58f,-.1f})),4);
            float glint=spec*(id>=3?25:13)+rim*(id>=3?54:30);
            set(k*3,color*(.42f+key*.67f)+V{glint+fill*10,glint+fill*17,glint+fill*24});
        }
    }
    // Local soft contact shadows for edges of overlapping surfaces.
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        int k=y*w+x;
        if(depth[k]<-1.e7f)continue;
        float occlusion=0;
        for(int i=0;i<16;i++){
            float radius=px*(.4f+.33f*(i%5));
            int xx=x+int(roundf(cosf(2.4f*i)*radius)),yy=y+int(roundf(sinf(2.4f*i)*radius));
            if(xx<0||yy<0||xx>=w||yy>=h)continue;
            float d=depth[yy*w+xx]-depth[k];
            if(d>0)occlusion+=sat((d/radius-.5f)*.7f)*sat(1-d/(14*px));
        }
        for(int j=0;j<3;j++) rgb[k*3+j]*=1.f-.033f*occlusion;
    }
}
