// Distance from the projected cloth edges to a convex CCW polygon.
// The caller checks the height span and excludes faces surrounding the axis.
// The closest points of two disjoint planar segments include an endpoint.
#include <algorithm>
#include <cmath>
#include <limits>
struct V {
    double x,y;
    V operator-(V b) const { return {x-b.x,y-b.y}; }
    double dot(V b) const { return x*b.x+y*b.y; }
    double cross(V b) const { return x*b.y-y*b.x; }
};
static double point(V a,V b,V p) {
    V d=b-a,r=p-a;
    double t=d.dot(d)>0 ? std::clamp(r.dot(d)/d.dot(d),0.,1.) : 0.;
    V h=r-V{t*d.x,t*d.y};
    return h.dot(h);
}

extern "C" void gap(int frames,int nodes,int edges,int count,const double* xyz,
                    const int* indices,const double* poly,double* result) {
    auto vertex=[](const double* ptr,int i) { return V{ptr[i*3],ptr[i*3+1]}; };
    for(int f=0;f<frames;++f,xyz+=3*nodes) {
        double best=std::numeric_limits<double>::infinity();
        for(int i=0;i<edges;++i) {
            V a=vertex(xyz,indices[2*i]),b=vertex(xyz,indices[2*i+1]);
            V d=b-a;
            bool outside=false,positive=true,negative=true;
            for(int j=0;j<count;++j) {
                V p=vertex(poly,j),q=vertex(poly,(j+1)%count);
                // Separating axes are normals of polygon sides and the segment.
                outside |= (q-p).cross(a-p)<0 && (q-p).cross(b-p)<0;
                positive &= d.cross(p-a)>0;
                negative &= d.cross(p-a)<0;
                best=std::min({best,point(a,b,p),point(p,q,a),point(p,q,b)});
            }
            if(!outside && !positive && !negative) { best=0.; break; }
        }
        result[f]=std::sqrt(best);
    }
}
