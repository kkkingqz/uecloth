// Keep 8.6 measurements, classify each intersecting pair by garment and body zones.
#include "../TissueUnderCloth/observe.cpp"
extern "C" void sections(int n,int m,int f,int g,int frames,int stride,const float* raw,
        const int* tri,const int* faces,const int* cut,const int* body,double* out) {
    Surface fabric(f,tri),skin(g,faces);
    vector<V> x(n),y(m);
    for(int t=0;t<frames;t++,raw+=stride,out+=10) {
        for(int i=0;i<n;i++)x[i]=read3(raw+3*i);
        for(int i=0;i<m;i++)y[i]=read3(raw+3*n+m+28+3*i);
        fabric.update(x.data());
        skin.update(y.data());
        Hits hit,fold;
        fabric.pairs(0,skin,0,hit);
        fabric.pairs(0,fabric,0,fold);
        set<int> touched;
        for(auto p:hit){
            out[cut[p[0]]]++;
            out[3+body[p[1]]]++;
            touched.insert(p[0]);
        }
        for(auto p:fold)
            if(cut[p[0]]==2 || cut[p[1]]==2)out[6]++;
        for(int k:touched){
            auto& face=fabric.tri(k);
            double& peak=out[7+cut[k]];
            for(int i=0;i<=6;i++)for(int j=0;j<=6-i;j++){
                V p=(face.p[0]*i+face.p[1]*j+face.p[2]*(6-i-j))*(1./6);
                peak=max(peak,10*depth(p,skin.b));
            }
        }
    }
}
