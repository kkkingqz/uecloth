// Reuse the 8.6 geometry observer and add contact locations, independent of garment UV.
#include "../TissueUnderCloth/observe.cpp"

extern "C" void regions(int n,int m,int f,int g,int frames,int stride,const float* raw,
        const int* tri,const int* faces,const int* zone,const int* marks,double* out) {
    Surface garment(f,tri),body(g,faces);
    vector<V> x(n),y(m);
    for(int t=0;t<frames;t++,raw+=stride,out+=8) {
        for(int i=0;i<n;i++)x[i]=read3(raw+3*i);
        for(int i=0;i<m;i++)y[i]=read3(raw+3*n+m+28+3*i);
        garment.update(x.data());
        body.update(y.data());
        Hits hit;
        garment.pairs(0,body,0,hit);
        for(auto p:hit)out[zone[p[1]]]++;
        for(int k=0;k<2;k++){
            Plane q;
            q.distance2=1.e6;
            V p=y[marks[k]];
            q.find(garment.b,0,p);
            out[6+k]=10*q.normal.dot(q.point-p);
        }
    }
}
