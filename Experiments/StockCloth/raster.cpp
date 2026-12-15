// Orthographic depth plot of the saved geometry, in centimetres.
#include <algorithm>
#include <cmath>
#include <vector>

struct V
{
    float x,y,z;
    V operator+(V b) const {return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b) const {return {x-b.x,y-b.y,z-b.z};}
    V operator*(float s) const {return {x*s,y*s,z*s};}
    V cross(V b) const {return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    V norm() const {return *this*(1/std::sqrt(std::max(1e-12f,x*x+y*y+z*z)));}
};
struct UV { float x,y; };
static float stripe(float value)
{
    return std::clamp((.135f-std::abs(value-5.f*std::round(value/5.f)))*14.f,0.f,1.f);
}
extern "C" void draw(unsigned char* image,float* depth,int w,int h,float scale,float ox,float oy,
                     float azimuth,float elevation,int n,const V* positions,int nf,const int* tri,
                     const UV* uv,int layer)
{
    std::vector<V> p(n),normal(n);
    float c=std::cos(azimuth),s=std::sin(azimuth),a=std::cos(elevation),b=std::sin(elevation);
    for(int i=0;i<n;++i)
    {
        V v=positions[i];
        float right=c*v.x+s*v.y,toward=s*v.x-c*v.y;
        p[i]={right,a*v.z-b*toward,b*v.z+a*toward};
    }
    for(int t=0;t<nf;++t)
    {
        int i=tri[3*t],j=tri[3*t+1],k=tri[3*t+2];
        V u=(p[j]-p[i]).cross(p[k]-p[i]);
        normal[i]=normal[i]+u;
        normal[j]=normal[j]+u;
        normal[k]=normal[k]+u;
    }
    for(int i=0;i<n;++i)
    {
        normal[i]=normal[i].norm();
        p[i].x=w*.5f+(p[i].x-ox)*scale;
        p[i].y=h*.5f-(p[i].y-oy)*scale;
    }
    for(int t=0;t<nf;++t)
    {
        int i=tri[3*t],j=tri[3*t+1],k=tri[3*t+2];
        V u=p[i],v=p[j],q=p[k],e=v-u,f=q-u;
        int x0=std::max(0,(int)std::floor(std::min({u.x,v.x,q.x})));
        int y0=std::max(0,(int)std::floor(std::min({u.y,v.y,q.y})));
        int x1=std::min(w,(int)std::ceil(std::max({u.x,v.x,q.x})));
        int y1=std::min(h,(int)std::ceil(std::max({u.y,v.y,q.y})));
        if (x0>=x1 || y0>=y1) continue;
        float det=e.x*f.y-e.y*f.x;
        if(std::abs(det)<1e-10f)continue;
        V face=V{e.x/scale,-e.y/scale,e.z}.cross({f.x/scale,-f.y/scale,f.z}).norm();
        for(int y=y0;y<y1;++y) for(int x=x0;x<x1;++x)
        {
            float dx=x+.5f-u.x,dy=y+.5f-u.y;
            float d=(dx*f.y-dy*f.x)/det,g=(e.x*dy-e.y*dx)/det,h0=1-d-g;
            if (d<0 || g<0 || h0<0)continue;
            float z=u.z+d*e.z+g*f.z;
            int pixel=y*w+x;
            if (z<=depth[pixel]) continue;
            depth[pixel]=z;
            V no=(normal[i]*h0+normal[j]*d+normal[k]*g).norm();
            if(layer) no=(no*.72f+face*.28f).norm();
            if(no.z<0) no=no*(-1);
            float brightness=.54f+.48f*(-.4f*no.x+.62f*no.y+.67f*no.z);
            V color={84,104,131};
            if(layer)
            {
                const UV* pattern=uv+t*3;
                float rx=h0*pattern[0].x+d*pattern[1].x+g*pattern[2].x;
                float ry=h0*pattern[0].y+d*pattern[1].y+g*pattern[2].y;
                float line=std::max(stripe(rx),stripe(ry));
                color=V{19,152,161}+V{96,54,48}*line;
                if(ry>22 && ry<23)color={247,174,67};
            }
            color=color*brightness+V{8,10,15};
            image[pixel*3]=std::min(255.f,color.x);
            image[pixel*3+1]=std::min(255.f,color.y);
            image[pixel*3+2]=std::min(255.f,color.z);
        }
    }
}
