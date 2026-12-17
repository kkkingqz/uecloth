// Orthographic depth map at 2 mm pitch, both sides visible. Input in millimetres.
#include <algorithm>
#include <cmath>

extern "C" void project(int count, const double* points, double* out)
{
    for (int k=0; k<count; ++k) {
        const auto a=points+9*k, b=a+3, c=a+6;
        const double u=b[0]-a[0], v=b[1]-a[1], w=c[0]-a[0], h=c[1]-a[1];
        const double det=u*h-v*w;
        if (std::abs(det)<1e-12) continue;
        auto lo=[&](int i) { return std::max(0,60+int(std::floor(std::min({a[i],b[i],c[i]})/2))); };
        auto hi=[&](int i) { return std::min(120,60+int(std::ceil(std::max({a[i],b[i],c[i]})/2))); };
        for(int j=lo(1);j<=hi(1);++j)
            for(int i=lo(0);i<=hi(0);++i){
                double x=2*i-120-a[0], y=2*j-120-a[1];
                double s=(x*h-y*w)/det, t=(u*y-v*x)/det;
                if(std::min({s,t,1-s-t}) < -1e-6) continue;
                auto& z=out[121*j+i];
                z=std::fmax(z,a[2]+s*(b[2]-a[2])+t*(c[2]-a[2]));
            }
    }
}
