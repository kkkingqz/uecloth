// Orthographic raster for measured shirt states. Material space is in centimetres.
#include "triangle-pairs.h"
extern "C" void draw(int w,int h,int n,int m,int body,const double* xyz,const int* tri,const double* uv,unsigned char* rgb){
    auto point=[&](int i){return V{xyz[3*i],xyz[3*i+1],xyz[3*i+2]};};
    vector<V> normals(n);
    for(int i=0;i<m;i++){
        auto k=tri+3*i;
        auto a=point(k[0]),b=point(k[1]),c=point(k[2]);
        auto v=(b-a).cross(c-a);
        for(int j=0;j<3;j++)normals[k[j]]=normals[k[j]]-V{-v.x,-v.y,-v.z};
    }
    vector<double> light(n),depth(w*h,-1000.);
    for(int i=0;i<n;i++){
        const V& v=normals[i];
        light[i]=.46+.62*max(0.,v.dot({.69,-.37,.62})/sqrt(max(1.e-10,v.dot(v))));
    }
    double scale=w/110.;
    auto screen=[&](V v){return V{w*.5+scale*v.y,h*.5-scale*(v.z-10),v.x};};
    for(int i=0;i<m;i++){
        auto k=tri+3*i;
        auto a=screen(point(k[0])),b=screen(point(k[1])),c=screen(point(k[2])),u=b-a,v=c-a;
        auto det=u.x*v.y-u.y*v.x;
        if(abs(det)<1.e-7)continue;
        int x0=max(0,int(min({a.x,b.x,c.x}))),x1=min(w-1,int(max({a.x,b.x,c.x})));
        int y0=max(0,int(min({a.y,b.y,c.y}))),y1=min(h-1,int(max({a.y,b.y,c.y})));
        for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
            double j=((x-a.x)*v.y-(y-a.y)*v.x)/det,l=(u.x*(y-a.y)-u.y*(x-a.x))/det,r=1-j-l;
            if(min({r,j,l})<-1.e-7)continue;
            double z=a.z+j*u.z+l*v.z;
            int p=y*w+x;
            if(z<=depth[p])continue;
            depth[p]=z;
            double value=r*light[k[0]]+j*light[k[1]]+l*light[k[2]];
            V color=(y>h*.715 && abs(x-w*.5)<.22*w) ? V{65,84,112} : V{159,175,187};
            if(i>=body){
                auto s=uv+(i-body)*6;
                double g=abs(remainder(s[0]*r+s[2]*j+s[4]*l,4.));
                double t=abs(remainder(s[1]*r+s[3]*j+s[5]*l,4.));
                color=min(g,t)<.105?V{255,225,158}:g<.78&&t<.78?V{31,73,105}:min(g,t)<.78?V{40,116,144}:V{57,153,167};
            }
            rgb[3*p]=min(255.,color.x*value);
            rgb[3*p+1]=min(255.,color.y*value);
            rgb[3*p+2]=min(255.,color.z*value);
        }
    }
}
