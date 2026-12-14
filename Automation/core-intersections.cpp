#include "triangle-tree.h"
// A core snapshot accompanies every 30th frame of the full-body recording.
// Restrict counts to faces touching at least one mobile skin particle.
int main() {
    FILE *mesh=fopen("whole.bin","rb"), *inner=fopen("core.raw","rb"), *outer=fopen("belt.raw","rb");
    int n,m;
    if(!mesh || !inner || !outer || fread(&n,4,1,mesh)!=1 || fread(&m,4,1,mesh)!=1 ||
       n<1 || n>14000 || m<1 || m>30000) return 1;
    vector<float> rest(4*n);
    vector<int> tri(3*m),active;
    if(fread(rest.data(),4,4*n,mesh)!=4*n || fread(tri.data(),4,3*m,mesh)!=3*m) return 1;
    for(int f=0;f<m;f++){
        bool mobile=false;
        for(int k=0;k<3;k++) {
            int id=tri[3*f+k];
            if(id<0 || id>=n) return 1;
            mobile |= rest[4*id+3]>0;
        }
        if(mobile) active.push_back(f);
    }
    if(fseek(outer,0,SEEK_END)) return 1;
    long stride=ftell(outer)/721;
    if(stride<12L*n || stride*721!=ftell(outer)) return 1;
    vector<float> pair(6*n);
    int count=active.size();
    for(int i=0;i<=720;i+=30){
        if(fread(pair.data(),12,n,inner)!=n || fseek(outer,i*stride,SEEK_SET) || fread(pair.data()+3*n,12,n,outer)!=n) return 1;
        vector<Patch> patches((2*count+31)/32);
        BodyTree tree{patches,{},{}};
        for(int f=0;f<2*count;f++){
            auto& face=patches[f/32].faces[f%32];
            for(int j=0;j<3;j++){
                int id=tri[3*active[f%count]+j]+n*(f/count);
                auto p=pair.data()+3*id;
                face.index[j]=id;
                face.p[j]={p[0],p[1],p[2]};
                face.box.add(face.p[j]);
            }
            tree.order.push_back(f);
        }
        tree.build(0,2*count);
        vector<array<int,2>> hits;
        tree.visit(0,0,hits);
        for(auto h:hits) if(h[0]<count)
            printf("%d,%s,%d,%d\n",i,h[1]<count?"self":"skin",active[h[0]],active[h[1]%count]);
    }
}
