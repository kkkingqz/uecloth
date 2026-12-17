// Units cm. Compute closest triangle distances, including interiors and edges.
// Keep the hierarchy across poses. The animated topology must not change.
#include "contacts.cpp"
#include <cmath>

extern "C" void distances(int nf, const int* tri,int n,int count,int frames,
                           const V* skin,const V* centre,double* out) {
    Surface body(nf,tri);
    for(int f=0; f<frames; ++f, skin+=n,centre+=count,out+=count) {
        body.update(skin);
        for(int j=0;j<count;++j) {
            Plane p;
            p.distance2=1.e6;
            p.find(body.b,0,centre[j]);
            out[j]=(p.normal.dot(centre[j]-p.point)>0 ? -1 : 1)*sqrt(p.distance2);
        }
    }
}

// Positive inside. Use the entire body for winding at rest.
extern "C" void winding(int nf,const int* tri,const V* skin,int count,const V* centre,double* out) {
    for(int i=0;i<count;++i) {
        double angle=0;
        for(int f=0;f<nf;++f) {
            V a=skin[tri[3*f]]-centre[i],b=skin[tri[3*f+1]]-centre[i],c=skin[tri[3*f+2]]-centre[i];
            double u=sqrt(norm2(a)),v=sqrt(norm2(b)),w=sqrt(norm2(c));
            angle+=atan2(a.dot(b.cross(c)),u*v*w+a.dot(b)*w+b.dot(c)*u+c.dot(a)*v);
        }
        out[i]=angle/(2*M_PI);
    }
}
extern "C" void gap(int n,int count,const V* skin,const V* centre,const double* radius,double* out) {
    for(int i=0;i<n;++i){
        double best=1.e6;
        for(int j=0;j<count;++j)best=min(best,sqrt(norm2(skin[i]-centre[j]))-radius[j]);
        out[i]=best;
    }
}
