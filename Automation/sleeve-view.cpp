// Orthographic rendering of the recorded triangles, without correcting collisions.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
struct Vec {
    float x,y,z;
    Vec operator+(Vec v)const{return {x+v.x,y+v.y,z+v.z};}
    Vec operator-(Vec v)const{return {x-v.x,y-v.y,z-v.z};}
    Vec operator*(float k)const{return {k*x,k*y,k*z};}
    Vec cross(Vec v)const{return {y*v.z-z*v.y,z*v.x-x*v.z,x*v.y-y*v.x};}
    float dot(Vec v)const{return x*v.x+y*v.y+z*v.z;}
    Vec unit()const{return *this*(1/sqrtf(max(1e-12f,dot(*this))));}
};
struct Face {int a,b,c;};
static void draw(const Vec* raw, unsigned char* pixels, int w, int h, int reverse,
                 int count, bool shoulder, bool cuff, bool hideOuter) {
    Vec p[1704],normal[1704]{};
    vector<Face> faces;
    const float scale=w/53.f;
    const float direction=reverse ? -1.f:1.f;
    for(int i=0;i<count;i++) {
        Vec v=raw[i];
        // Elbow plane in profile. A small tilt reveals the fold depth.
        float up=v.x*.9578f - v.y*.2874f;
        p[i]={w*.5f+scale*(v.z*.866f+up*.5f+1.f), h*.61f+scale*(v.z*.5f-up*.866f+2.f),
              direction*scale*(v.y*.9578f+v.x*.2874f)};
        if(shoulder) {
            const float a=.8f*v.z+.6f*v.x, b=.8f*v.x-.6f*v.z;
            p[i]={w*.5f+scale*(a-1.f),h*.5f-scale*(.866f*b-.5f*v.y-10.f),
                  direction*scale*(.866f*v.y+.5f*b)};
        }
        if(i/24==28 || i/24==49 || i/24==70) continue;
        if(hideOuter && i>=696 && i<1200) continue;
        int j=i%24==23?i-23:i+1;
        faces.push_back({i,j,j+24});
        faces.push_back({i,j+24,i+24});
    }
    for(auto [a,b,c]:faces) {
        Vec n=(p[b]-p[a]).cross(p[c]-p[a]).unit();
        for(int i:{a,b,c})normal[i]=normal[i]+n;
    }
    for(auto& n:normal) n=n.unit();
    vector<float> depth(w*h,-1e6f);
    auto color=[&](int k,Vec rgb){
        for(float channel:{rgb.x,rgb.y,rgb.z}) pixels[k++]=(unsigned char)clamp(channel,0.f,255.f);
    };
    for(int j=0;j<h;j++) for(int i=0;i<w;i++) color((j*w+i)*3,Vec{22,34,49}*(1.04f-.2f*j/h));
    for(auto [a,b,c]:faces) {
        Vec A=p[a],B=p[b],C=p[c],ab=B-A,ac=C-A;
        float det=ab.x*ac.y-ac.x*ab.y;
        if(abs(det)<1e-6)continue;
        int x0=max(0,int(min({A.x,B.x,C.x}))),x1=min(w-1,int(max({A.x,B.x,C.x})));
        int y0=max(0,int(min({A.y,B.y,C.y}))),y1=min(h-1,int(max({A.y,B.y,C.y})));
        for(int y=y0;y<=y1;y++) for(int x=x0;x<=x1;x++){
            float dx=x+.5f-A.x,dy=y+.5f-A.y;
            float s=(dx*ac.y-dy*ac.x)/det,t=(ab.x*dy-ab.y*dx)/det,r=1-s-t;
            if(min({s,t,r})<-.00001f)continue;
            int k=y*w+x;
            float z=A.z*r+B.z*s+C.z*t;
            if(z<=depth[k]) continue;
            depth[k]=z;
            Vec n=(normal[a]*r+normal[b]*s+normal[c]*t).unit();
            if(n.z<0)n=n*(-1);
            float light=.29f+.69f*max(0.f,n.dot({-.35f,-.64f,.68f}))+.18f*n.z;
            float shine=20*powf(max(0.f,n.dot({-.19f,-.34f,.92f})),20);
            float row=r*(a/24)+s*(b/24)+t*(c/24);
            Vec base={222,179,145};
            if(a>=696){
                base={31,168,166};
                float edge=min(row-29,49-row);
                if(edge<.86f)base={16,98,111};
                if(abs(edge-.65f)<.105f || abs(edge-1.15f)<.09f)base={255,185,94};
                if(abs(row-39)<.06f)base={90,211,194};
                if(cuff && row>46.95f) {
                    base={237,121,52};
                    if(abs(row-47.20f)<.07f || abs(row-48.77f)<.07f)base={255,212,136};
                }
                if(a>=1200){
                    base={129,118,215};
                    if(row>69.35f || row<50.65f)base={83,74,162};
                    if(abs(row-69.60f)<.08f)base={199,190,255};
                }
            }
            color(k*3,base*light+Vec{shine,shine,shine});
        }
    }
}

extern "C" void render(const Vec* raw, unsigned char* pixels, int w, int h, int reverse) {
    draw(raw,pixels,w,h,reverse,1200,false,false,false);
}

extern "C" void render_layers(const Vec* raw, unsigned char* pixels, int w, int h, int reverse,
                              int count, int cuff, int hideOuter) {
    draw(raw,pixels,w,h,reverse,count,true,cuff,hideOuter);
}
