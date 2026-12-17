// Same triangle predicates and tube topology as Automation/tube-check.cpp.
// Test the prescribed arm pose against the previous and the accepted cloth.
#include "triangle-pairs.h"

struct Hit {
    int count=0, arm=-1, cloth=-1;
};
Hit compare(const vector<Patch>& a,const vector<Patch>& b) {
    Hit hit;
    for(size_t i=0;i<a.size();++i) for(size_t j=0;j<b.size();++j) {
        if(!a[i].box.overlaps(b[j].box)) continue;
        for(int u=0;u<a[i].size;++u) if(a[i].faces[u].box.overlaps(b[j].box))
            for(int v=0;v<b[j].size;++v) if(a[i].faces[u].intersects(b[j].faces[v],false)) {
                if(!hit.count) { hit.arm=int(i)*12+u; hit.cloth=int(j)*12+v; }
                ++hit.count;
            }
    }
    return hit;
}
int main(int argc,char** argv) {
    if(argc!=2) return 1;
    auto file=fopen(argv[1],"rb");
    constexpr int stride=50*24*3;
    if(!file || fseek(file,0,SEEK_END)) return 1;
    long size=ftell(file);
    if(size<=0 || size%(stride*sizeof(float))) return 1;
    int n=int(size/(stride*sizeof(float)));
    rewind(file);
    vector<float> x(stride*n);
    if(fread(x.data(),sizeof(float),x.size(),file)!=x.size()) return 1;
    fclose(file);
    vector<array<int,8>> rows(n);
    #pragma omp parallel for
    for(int i=0;i<n;++i) {
        auto p=x.data()+i*stride;
        auto a=surface(p,0,29),b=surface(p,29,21);
        auto post=compare(a,b);
        auto pre=i && memcmp(p,p-stride,29*24*3*sizeof(float)) ?
            compare(a,surface(p-stride,29,21)):i?Hit{}:post;
        rows[i]={pre.count,post.count,pairs(a,a),pairs(b,b),pre.arm,pre.cloth,post.arm,post.cloth};
    }
    for(int i=0;i<n;++i) {
        auto r=rows[i];
        if(i && !memcmp(x.data()+i*stride,x.data()+(i-1)*stride,29*24*3*sizeof(float))) {
            r[0]=rows[i-1][1]; r[4]=rows[i-1][6]; r[5]=rows[i-1][7];
        }
        for(int k=0;k<8;++k) printf("%d%c",r[k],k==7?'\n':' ');
    }
}
